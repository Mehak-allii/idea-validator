"""M4 Scouts service: on-demand scouting (CronJobs use src.cli)."""
from __future__ import annotations

import os
import threading

import psycopg
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from . import db
from .cli import SOURCES, run_source

SERVICE = "scouts"
app = FastAPI(title="M4 Scouts")
LAST_RUNS: list[dict] = []


class ScoutRequest(BaseModel):
    source: str
    max: int = Field(default=200, ge=1, le=2000)


@app.get("/health")
def health():
    return {"status": "ok", "service": SERVICE}


@app.get("/ready")
def ready():
    return {"status": "ready", "service": SERVICE, "version": os.getenv("APP_VERSION", "dev")}


def _run(source: str, max_items: int) -> None:
    with psycopg.connect(db.dsn()) as conn:
        db.ensure_schema(conn)
        LAST_RUNS.append(run_source(source, max_items, conn))
        del LAST_RUNS[:-20]


@app.post("/scout", status_code=202)
def scout(req: ScoutRequest):
    if req.source not in SOURCES:
        raise HTTPException(422, f"unknown source {req.source}; use one of {list(SOURCES)}")
    threading.Thread(target=_run, args=(req.source, req.max), daemon=True).start()
    return {"status": "started", "source": req.source, "max": req.max}


@app.get("/runs")
def runs():
    return LAST_RUNS
