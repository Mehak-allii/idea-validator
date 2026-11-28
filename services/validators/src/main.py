"""M9 validators: Four parallel scorers."""
import os

from fastapi import FastAPI, HTTPException

SERVICE = "validators"
app = FastAPI(title="M9 validators")


@app.get("/health")
def health():
    """Process is alive."""
    return {"status": "ok", "service": SERVICE}


@app.get("/ready")
def ready():
    """Can serve now (later: check DB / dependencies here)."""
    return {"status": "ready", "service": SERVICE, "version": os.getenv("APP_VERSION", "dev")}

@app.post("/validate")
def validators_0():
    # TODO: implemented in a later phase
    raise HTTPException(501, "not implemented yet")
