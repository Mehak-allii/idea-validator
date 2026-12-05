"""M13 AgentOps: stores run traces, serves metrics, replay, drift and a dashboard.

The orchestrator posts one event per step (start/end, time, spend, detail). Everything here is read-only
analysis of those events, so tracing can never change a verdict.
"""
from __future__ import annotations

import os
from datetime import datetime, timezone
from typing import Any, Optional

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from . import analytics, dashboard
from .store import make_store

SERVICE = "agentops"
app = FastAPI(title="M13 AgentOps")
_store: dict = {}
ORCH_URL = os.getenv("ORCHESTRATOR_URL", "http://orchestrator:8000")
VERDICT_URL = os.getenv("VERDICT_URL", "http://verdict:8000")


def store():
    if "s" not in _store:
        _store["s"] = make_store()
    return _store["s"]


@app.get("/health")
def health():
    return {"status": "ok", "service": SERVICE}


@app.get("/ready")
def ready():
    return {"status": "ready", "service": SERVICE, "version": os.getenv("APP_VERSION", "dev")}


@app.post("/traces", status_code=202)
def add_trace(event: dict):
    if not event.get("run_id") or not event.get("step") or not event.get("status"):
        raise HTTPException(422, "run_id, step and status are required")
    store().add(event)
    return {"stored": True}


@app.get("/runs/{run_id}/trace", response_model=None)
def trace(run_id: str, view: str = "json"):
    events = store().run(run_id)
    if not events:
        raise HTTPException(404, "no trace for this run")
    summary = analytics.run_summary(events)
    if view == "html":
        return HTMLResponse(dashboard.render_trace(run_id, events, summary))
    return {"run_id": run_id, "summary": summary, "events": events}


@app.get("/runs/{run_id}/replay")
def replay(run_id: str):
    """Re-run the deterministic verdict step from the recorded inputs and check the result is identical."""
    try:
        run = httpx.get(f"{ORCH_URL}/runs/{run_id}", timeout=10).raise_for_status().json()
    except httpx.HTTPError as e:
        raise HTTPException(502, f"orchestrator: {e.__class__.__name__}")
    req, original = run.get("verdict_request"), run.get("verdict") or {}
    if not req:
        raise HTTPException(409, "run has no recorded verdict request (older run or not finished)")
    try:
        again = httpx.post(f"{VERDICT_URL}/verdict", json=req, timeout=30).raise_for_status().json()
    except httpx.HTTPError as e:
        raise HTTPException(502, f"verdict: {e.__class__.__name__}")
    same = again.get("verdict") == original.get("verdict") and again.get("score") == original.get("score")
    return {"run_id": run_id, "identical": same,
            "original": {k: original.get(k) for k in ("verdict", "score", "confidence", "stability")},
            "replayed": {k: again.get(k) for k in ("verdict", "score", "confidence", "stability")},
            "inputs": {"scores": len(req.get("scores", [])), "rubrics_version": req.get("rubrics_version"),
                       "engine_version": again.get("engine_version")}}


@app.get("/metrics")
def metrics():
    return {**analytics.metrics(store().recent()), "tools": tool_metrics()}


def _scored_runs() -> list[dict]:
    rows = [analytics.run_summary(evs) for evs in analytics.by_run(store().recent(1000)).values()]
    rows = [r for r in rows if r["scores"] and r["kind"] in ("validate", "whatif", None)]
    return sorted(rows, key=lambda r: str(r["started"]))


@app.get("/drift")
def drift(baseline: int = 0, recent: int = 0):
    """Oldest `baseline` scored runs vs newest `recent` (default: split all runs in half)."""
    rows = _scored_runs()
    half = max(len(rows) // 2, 1)
    b, r = rows[: baseline or half], rows[-(recent or half):]
    report = analytics.drift(b, r)
    report["created"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    report["data"] = store().kb_stats()   # freshness and niche coverage of the knowledge base
    return report


def tool_metrics() -> dict:
    try:
        m = httpx.get(f"{os.getenv('TOOLS_URL', 'http://tools:8000')}/metrics", timeout=3).json()
    except (httpx.HTTPError, ValueError):
        return {}
    total = (m.get("fetches", 0) or 0) + (m.get("cache_hits", 0) or 0)
    m["cache_hit_rate"] = round(m.get("cache_hits", 0) / total, 3) if total else None
    return m


class Report(BaseModel):
    kind: str = "agent"
    report: dict


@app.post("/eval-reports", status_code=201)
def add_report(body: Report):
    store().add_report(body.kind, body.report)
    return {"stored": True}


@app.get("/eval-reports/latest")
def latest_report(kind: str = "agent") -> Optional[dict[str, Any]]:
    r = store().latest_report(kind)
    if r is None:
        raise HTTPException(404, "no report yet")
    return r


@app.get("/dashboard", response_class=HTMLResponse)
def dash():
    events = store().recent()
    runs = sorted((analytics.run_summary(e) for e in analytics.by_run(events).values()),
                  key=lambda r: str(r["started"]), reverse=True)
    return dashboard.render(analytics.metrics(events), runs, store().latest_report("agent"), drift(), tool_metrics())
