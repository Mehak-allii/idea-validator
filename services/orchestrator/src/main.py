"""M3 orchestrator: Supervisor running Discover and Validate state machines."""
import os

from fastapi import FastAPI, HTTPException

SERVICE = "orchestrator"
app = FastAPI(title="M3 orchestrator")


@app.get("/health")
def health():
    """Process is alive."""
    return {"status": "ok", "service": SERVICE}


@app.get("/ready")
def ready():
    """Can serve now (later: check DB / dependencies here)."""
    return {"status": "ready", "service": SERVICE, "version": os.getenv("APP_VERSION", "dev")}

@app.post("/runs")
def orchestrator_0():
    # TODO: implemented in a later phase
    raise HTTPException(501, "not implemented yet")
