"""M12 critic: Critic and guardrails."""
import os

from fastapi import FastAPI, HTTPException

SERVICE = "critic"
app = FastAPI(title="M12 critic")


@app.get("/health")
def health():
    """Process is alive."""
    return {"status": "ok", "service": SERVICE}


@app.get("/ready")
def ready():
    """Can serve now (later: check DB / dependencies here)."""
    return {"status": "ready", "service": SERVICE, "version": os.getenv("APP_VERSION", "dev")}

@app.post("/check")
def critic_0():
    # TODO: implemented in a later phase
    raise HTTPException(501, "not implemented yet")
