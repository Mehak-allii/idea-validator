"""M9 Validation agents service: POST /score runs the four agents in parallel."""
from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor
from typing import Optional

from fastapi import FastAPI
from pydantic import BaseModel

from . import features, llm, rubrics
from .scorers import agents_for, run_agent

SERVICE = "validators"
app = FastAPI(title="M9 Validation agents")


class Evidence(BaseModel):
    evidence_id: str
    card_id: str
    name: str = ""
    quote: str = ""
    source: str = ""
    published_at: Optional[str] = None


class ScoreRequest(BaseModel):
    idea: dict
    profile: dict
    evidence: list[Evidence]
    dimensions: Optional[list[str]] = None


@app.get("/health")
def health():
    return {"status": "ok", "service": SERVICE}


@app.get("/ready")
def ready():
    return {"status": "ready", "service": SERVICE, "rubrics": rubrics.version(), "model": llm.model_name(),
            "version": os.getenv("APP_VERSION", "dev")}


@app.post("/score")
def score(req: ScoreRequest):
    ev = [e.model_dump() for e in req.evidence]
    feats = features.compute(req.idea, req.profile, ev)
    agents = agents_for(req.dimensions)
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda a: run_agent(a, req.idea, req.profile, feats, ev), agents))
    out: dict = {"scores": [], "features": feats, "rubrics_version": rubrics.version(), "model": llm.model_name(),
                 "usage": {"prompt_tokens": 0, "completion_tokens": 0, "cost_usd": 0.0}, "agents": {}}
    for r in results:
        out["scores"].extend(r["scores"])
        for k in ("prompt_tokens", "completion_tokens", "cost_usd"):
            out["usage"][k] += r["usage"].get(k, 0)
        for k in ("est_effort_hours", "duplicate_product", "risk_blocker"):
            if k in r:
                out[k] = r[k]
        out["agents"][r["agent"]] = {"error": r["error"], "abstained": [s["dimension"] for s in r["scores"] if not s["evidence_ids"]],
                                     "model": r["usage"].get("model"), "fallback": r.get("fallback", False),
                                     "fallback_reason": r.get("fallback_reason")}
    out["fallbacks"] = sum(1 for a in out["agents"].values() if a["fallback"])
    out["usage"]["cost_usd"] = round(out["usage"]["cost_usd"], 6)
    return out
