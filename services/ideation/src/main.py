"""M8 ideation: Ideator, Gap Analyst, Skeptic debate."""
import os

from fastapi import FastAPI, HTTPException

SERVICE = "ideation"
app = FastAPI(title="M8 ideation")


@app.get("/health")
def health():
    """Process is alive."""
    return {"status": "ok", "service": SERVICE}


@app.get("/ready")
def ready():
    """Can serve now (later: check DB / dependencies here)."""
    return {"status": "ready", "service": SERVICE, "version": os.getenv("APP_VERSION", "dev")}

@app.post("/ideate")
def ideation_0():
    # TODO: implemented in a later phase
    raise HTTPException(501, "not implemented yet")
