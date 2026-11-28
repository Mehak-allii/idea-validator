"""M13 agentops: Tracing, budgets, metrics, eval."""
import os

from fastapi import FastAPI, HTTPException

SERVICE = "agentops"
app = FastAPI(title="M13 agentops")


@app.get("/health")
def health():
    """Process is alive."""
    return {"status": "ok", "service": SERVICE}


@app.get("/ready")
def ready():
    """Can serve now (later: check DB / dependencies here)."""
    return {"status": "ready", "service": SERVICE, "version": os.getenv("APP_VERSION", "dev")}

@app.post("/trace")
def agentops_0():
    # TODO: implemented in a later phase
    raise HTTPException(501, "not implemented yet")


@app.get("/runs/{id}/trace")
def agentops_1():
    # TODO: implemented in a later phase
    raise HTTPException(501, "not implemented yet")


@app.get("/metrics")
def agentops_2():
    # TODO: implemented in a later phase
    raise HTTPException(501, "not implemented yet")
