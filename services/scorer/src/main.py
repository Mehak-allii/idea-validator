"""M10 scorer: Fine-tuned scoring model server."""
import os

from fastapi import FastAPI, HTTPException

SERVICE = "scorer"
app = FastAPI(title="M10 scorer")


@app.get("/health")
def health():
    """Process is alive."""
    return {"status": "ok", "service": SERVICE}


@app.get("/ready")
def ready():
    """Can serve now (later: check DB / dependencies here)."""
    return {"status": "ready", "service": SERVICE, "version": os.getenv("APP_VERSION", "dev")}

@app.post("/score")
def scorer_0():
    # TODO: implemented in a later phase
    raise HTTPException(501, "not implemented yet")
