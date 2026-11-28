"""M6 kb: Knowledge base: hybrid search with reranking."""
import os

from fastapi import FastAPI, HTTPException

SERVICE = "kb"
app = FastAPI(title="M6 kb")


@app.get("/health")
def health():
    """Process is alive."""
    return {"status": "ok", "service": SERVICE}


@app.get("/ready")
def ready():
    """Can serve now (later: check DB / dependencies here)."""
    return {"status": "ready", "service": SERVICE, "version": os.getenv("APP_VERSION", "dev")}

@app.post("/search")
def kb_0():
    # TODO: implemented in a later phase
    raise HTTPException(501, "not implemented yet")
