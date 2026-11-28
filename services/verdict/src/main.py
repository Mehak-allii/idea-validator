"""M11 Verdict Engine service: POST /verdict, POST /whatif, /health, /ready."""
from fastapi import FastAPI, HTTPException

from .engine import apply_whatif, decide
from .models import EngineConfig, Verdict, VerdictRequest, WhatIfRequest

app = FastAPI(title="M11 Verdict Engine")
CFG = EngineConfig.load()


@app.get("/health")
def health():
    return {"status": "ok", "service": "verdict"}


@app.get("/ready")
def ready():
    return {"status": "ready", "config": CFG.engine_version}


@app.post("/verdict", response_model=Verdict)
def verdict(req: VerdictRequest):
    try:
        return decide(req, CFG)
    except ValueError as e:
        raise HTTPException(422, str(e))


@app.post("/whatif", response_model=Verdict)
def whatif(req: WhatIfRequest):
    try:
        return apply_whatif(req, req.dimension, req.new_score, CFG)
    except ValueError as e:
        raise HTTPException(422, str(e))
