"""M5 tools: Tool layer: the only exit to the internet."""
import os

from fastapi import FastAPI, HTTPException

SERVICE = "tools"
app = FastAPI(title="M5 tools")


@app.get("/health")
def health():
    """Process is alive."""
    return {"status": "ok", "service": SERVICE}


@app.get("/ready")
def ready():
    """Can serve now (later: check DB / dependencies here)."""
    return {"status": "ready", "service": SERVICE, "version": os.getenv("APP_VERSION", "dev")}

@app.post("/fetch")
def tools_0():
    # TODO: implemented in a later phase
    raise HTTPException(501, "not implemented yet")
