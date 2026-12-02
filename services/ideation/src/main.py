"""M8 Idea Generator service: POST /ideas runs ideation + debate for each proposed idea."""
from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor
from typing import Optional

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from . import clients, llm
from .agents import MAX_ROUNDS, add_usage, debate, ideate

SERVICE = "ideation"
app = FastAPI(title="M8 Idea Generator agents")


class IdeasRequest(BaseModel):
    profile: dict
    n: int = Field(default=4, ge=1, le=8)
    niche: Optional[str] = None
    max_rounds: int = Field(default=MAX_ROUNDS, ge=1, le=MAX_ROUNDS)


@app.get("/health")
def health():
    return {"status": "ok", "service": SERVICE}


@app.get("/ready")
def ready():
    return {"status": "ready", "service": SERVICE, "model": llm.model_name(), "version": os.getenv("APP_VERSION", "dev")}


@app.post("/ideas")
def ideas(req: IdeasRequest):
    try:
        gaps = clients.gaps(top=max(req.n, 6))
    except Exception as e:
        raise HTTPException(502, f"analyst unavailable: {e}")
    if req.niche:
        gaps = [g for g in gaps if g["niche"] == req.niche] or [{"niche": req.niche, "gap_score": 1, "trend": "flat"}]
    try:
        proposed, usage = ideate(gaps, req.profile, req.n)
    except llm.LLMError as e:
        raise HTTPException(502, f"ideator failed: {e}")
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda i: debate(i, clients.search, clients.check_claims, req.max_rounds), proposed))
    for r in results:
        add_usage(usage, r["usage"])
    return {"gaps": gaps, "kept": [r for r in results if r["status"] == "kept"],
            "dropped": [r for r in results if r["status"] == "dropped"], "usage": usage, "model": llm.model_name()}
