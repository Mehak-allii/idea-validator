"""M7 analyst: Niche and trend analyst."""
import os

from fastapi import FastAPI, HTTPException

SERVICE = "analyst"
app = FastAPI(title="M7 analyst")


@app.get("/health")
def health():
    """Process is alive."""
    return {"status": "ok", "service": SERVICE}


@app.get("/ready")
def ready():
    """Can serve now (later: check DB / dependencies here)."""
    return {"status": "ready", "service": SERVICE, "version": os.getenv("APP_VERSION", "dev")}

@app.get("/niches")
def analyst_0():
    # TODO: implemented in a later phase
    raise HTTPException(501, "not implemented yet")


@app.get("/gaps")
def analyst_1():
    # TODO: implemented in a later phase
    raise HTTPException(501, "not implemented yet")
