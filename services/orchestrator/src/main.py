"""M3 Orchestrator API. Runs execute in a background thread pool; progress streams as SSE."""
from __future__ import annotations

import asyncio
import json
import os
from concurrent.futures import ThreadPoolExecutor
from typing import Optional

from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from .engine import TERMINAL, Orchestrator
from .store import make_store

SERVICE = "orchestrator"
app = FastAPI(title="M3 Orchestrator")
POOL = ThreadPoolExecutor(max_workers=int(os.getenv("ORCH_WORKERS", "4")))
_orch: dict = {}


def orch() -> Orchestrator:
    if "o" not in _orch:
        _orch["o"] = Orchestrator(make_store(), runner=lambda fn: POOL.submit(fn))
    return _orch["o"]


class Idea(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    problem: str = ""
    customer: str = ""
    solution: str = ""


class ValidateRequest(BaseModel):
    user_id: str
    idea: Idea
    profile: dict
    profile_version: int = 1
    answers: Optional[dict] = None


class DiscoverRequest(BaseModel):
    user_id: str
    profile: dict
    n: int = Field(default=4, ge=1, le=8)
    niche: Optional[str] = None


class WhatIfRequest(BaseModel):
    profile: Optional[dict] = None
    idea: Optional[dict] = None


class ChallengeRequest(BaseModel):
    dimension: str
    objection: str = Field(min_length=3, max_length=1000)
    evidence_ids: list[str] = []


def summary(r: dict) -> dict:
    v = r.get("verdict") or {}
    return {"run_id": r["run_id"], "kind": r["kind"], "status": r["status"], "idea_id": r.get("idea_id"),
            "version": r.get("version"), "parent_run_id": r.get("parent_run_id"), "created_at": r["created_at"],
            "title": (r.get("idea") or {}).get("title"), "verdict": v.get("verdict"), "score": v.get("score"),
            "stability": v.get("stability")}


@app.get("/health")
def health():
    return {"status": "ok", "service": SERVICE}


@app.get("/ready")
def ready():
    try:
        orch()
    except Exception as e:
        raise HTTPException(503, f"store not ready: {e.__class__.__name__}")
    return {"status": "ready", "service": SERVICE, "version": os.getenv("APP_VERSION", "dev")}


@app.post("/validate", status_code=202)
def validate(req: ValidateRequest):
    r = orch().validate(req.user_id, req.idea.model_dump(), req.profile, req.profile_version, req.answers)
    return {"run_id": r["run_id"], "status": r["status"]}


@app.post("/discover", status_code=202)
def discover(req: DiscoverRequest):
    r = orch().discover(req.user_id, req.profile, req.n, req.niche)
    return {"run_id": r["run_id"], "status": r["status"]}


@app.get("/runs")
def runs(user_id: str, kind: Optional[str] = None):
    return {"runs": [summary(r) for r in orch().store.list(user_id, kind)]}


@app.get("/runs/{run_id}")
def get_run(run_id: str):
    r = orch().store.get(run_id)
    if not r:
        raise HTTPException(404, "run not found")
    return r


def _action(fn, *args, **kw):
    try:
        return fn(*args, **kw)
    except ValueError as e:
        raise HTTPException(409, str(e))


@app.post("/runs/{run_id}/approve")
def approve(run_id: str):
    r = _action(orch().approve, run_id)
    return {"run_id": r["run_id"], "status": r["status"]}


@app.post("/runs/{run_id}/answers")
def answers(run_id: str, body: dict):
    r = _action(orch().answer, run_id, body.get("answers", body))
    return {"run_id": r["run_id"], "status": r["status"]}


@app.post("/runs/{run_id}/whatif", status_code=202)
def whatif(run_id: str, req: WhatIfRequest):
    r = _action(orch().whatif, run_id, req.profile, req.idea)
    return {"run_id": r["run_id"], "status": r["status"], "version": r["version"]}


@app.post("/runs/{run_id}/challenge")
def challenge(run_id: str, req: ChallengeRequest):
    return _action(orch().challenge, run_id, req.dimension, req.objection, req.evidence_ids)


@app.get("/runs/{run_id}/events")
async def events(run_id: str, after: int = -1):
    store = orch().store
    if not store.get(run_id):
        raise HTTPException(404, "run not found")

    async def gen():
        last, idle = after, 0
        while True:
            r = await asyncio.to_thread(store.get, run_id)
            new = [e for e in r["trace"] if e["seq"] > last]
            for e in new:
                last = e["seq"]
                yield f"event: step\ndata: {json.dumps(e)}\n\n"
            if r["status"] in TERMINAL:
                yield f"event: end\ndata: {json.dumps({'status': r['status']})}\n\n"
                return
            idle = 0 if new else idle + 1
            if idle and idle % 20 == 0:
                yield ": keep-alive\n\n"
            await asyncio.sleep(0.7)
    return StreamingResponse(gen(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
