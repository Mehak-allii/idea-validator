"""M10 scorer: serves the fine-tuned scoring model.

The model runs in the llama.cpp server sidecar (same pod, http://127.0.0.1:8080). This wrapper builds the
same prompt used in training, asks for JSON that matches a schema, validates the answer (retry once),
drops invented evidence ids and abstains without evidence. If the model is missing or keeps failing it
answers 503, and M9 falls back to the hosted model (and logs the fallback).
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Optional

import httpx
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from .prompt import JSON_SCHEMA, clean, messages

SERVICE = "scorer"
LLAMA_URL = os.getenv("LLAMA_URL", "http://127.0.0.1:8080")
MODEL_NAME = os.getenv("SCORER_MODEL_NAME", "qwen2.5-1.5b-lora-r1")
app = FastAPI(title="M10 scorer")
METRICS = {"requests": 0, "ok": 0, "invalid_json": 0, "retries": 0, "unavailable": 0, "abstained": 0}


def rubrics() -> dict[str, dict]:
    d = Path(os.getenv("RUBRICS_DIR", "/app/rubrics"))
    if not d.exists():
        d = Path(__file__).resolve().parents[3] / "rubrics"
    return {json.loads(p.read_text())["dimension"]: json.loads(p.read_text()) for p in d.glob("*.json")}


class ScoreRequest(BaseModel):
    idea: dict
    profile: dict
    evidence: list[dict]
    dimension: str


def model_loaded() -> bool:
    try:
        return httpx.get(f"{LLAMA_URL}/health", timeout=2).status_code == 200
    except httpx.HTTPError:
        return False


@app.get("/health")
def health():
    return {"status": "ok", "service": SERVICE}


@app.get("/ready")
def ready():
    # Always ready so a missing model never blocks a deployment; callers fall back to the hosted model.
    return {"status": "ready", "service": SERVICE, "model": MODEL_NAME, "model_loaded": model_loaded(),
            "version": os.getenv("APP_VERSION", "dev")}


@app.get("/metrics")
def metrics():
    return METRICS


def ask(msgs: list[dict]) -> Optional[dict]:
    r = httpx.post(f"{LLAMA_URL}/v1/chat/completions", timeout=120, json={
        "model": MODEL_NAME, "messages": msgs, "temperature": 0, "max_tokens": 200,
        "response_format": {"type": "json_object", "schema": JSON_SCHEMA}})
    r.raise_for_status()
    try:
        out = json.loads(r.json()["choices"][0]["message"]["content"])
        float(out["score"])
        return out
    except (KeyError, ValueError, TypeError, json.JSONDecodeError):
        return None


@app.post("/score")
def score(req: ScoreRequest):
    METRICS["requests"] += 1
    rub = rubrics().get(req.dimension)
    if rub is None:
        raise HTTPException(422, f"unknown dimension {req.dimension}")
    msgs = messages(req.idea, req.profile, req.evidence, req.dimension, rub)
    t0 = time.time()
    try:
        out = ask(msgs)
        if out is None:
            METRICS["retries"] += 1
            out = ask(msgs + [{"role": "user", "content": "Your answer was not valid JSON for the schema. Reply with JSON only."}])
    except httpx.HTTPError as e:
        METRICS["unavailable"] += 1
        raise HTTPException(503, f"model unavailable: {e.__class__.__name__}")
    if out is None:
        METRICS["invalid_json"] += 1
        raise HTTPException(502, "model output failed schema validation after retry")
    res = clean(out, {e["evidence_id"] for e in req.evidence}, req.dimension)
    METRICS["ok"] += 1
    if not res["evidence_ids"]:
        METRICS["abstained"] += 1
    return {"dimension": req.dimension, **res, "model": MODEL_NAME, "latency_ms": int((time.time() - t0) * 1000)}
