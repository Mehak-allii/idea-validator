"""M6 Knowledge Base: POST /search (hybrid + rerank, filters, card ids for citations), GET /stats."""
from __future__ import annotations

import os
from typing import Optional

import psycopg
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from .embed import get_embedder
from .rerank import get_reranker
from .search import MODES, search
from .store import PgStore

SERVICE = "kb"
app = FastAPI(title="M6 Knowledge Base")
_models: dict = {}


def dsn() -> str:
    if os.getenv("DATABASE_URL"):
        return os.environ["DATABASE_URL"]
    return (f"postgresql://{os.getenv('POSTGRES_USER', 'ideas')}:{os.getenv('POSTGRES_PASSWORD', '')}"
            f"@{os.getenv('POSTGRES_HOST', 'postgres')}:{os.getenv('POSTGRES_PORT', '5432')}/{os.getenv('POSTGRES_DB', 'ideas')}")


def models():
    if not _models:
        _models["embedder"] = get_embedder()
        _models["reranker"] = get_reranker()
    return _models["embedder"], _models["reranker"]


def connect():
    conn = psycopg.connect(dsn())
    from pgvector.psycopg import register_vector
    register_vector(conn)
    return conn


class Filters(BaseModel):
    source: Optional[list[str] | str] = None
    niche: Optional[str] = None
    date_from: Optional[str] = None
    date_to: Optional[str] = None


class SearchRequest(BaseModel):
    query: str = Field(min_length=2, max_length=500)
    k: int = Field(default=10, ge=1, le=50)
    filters: Filters = Filters()
    mode: str = "hybrid_rerank"


@app.get("/health")
def health():
    return {"status": "ok", "service": SERVICE}


@app.get("/ready")
def ready():
    try:
        with psycopg.connect(dsn(), connect_timeout=3) as c:
            c.execute("SELECT 1")
    except psycopg.Error as e:
        raise HTTPException(503, f"database not reachable: {e.__class__.__name__}")
    return {"status": "ready", "service": SERVICE, "version": os.getenv("APP_VERSION", "dev")}


@app.post("/search")
def search_endpoint(req: SearchRequest):
    if req.mode not in MODES:
        raise HTTPException(422, f"mode must be one of {MODES}")
    embedder, reranker = models()
    with connect() as conn:
        items = search(PgStore(conn), embedder, reranker, req.query, req.k,
                       req.filters.model_dump(exclude_none=True), req.mode)
    return {"query": req.query, "mode": req.mode, "embed_model": embedder.name,
            "rerank_model": getattr(reranker, "name", None), "items": items}


@app.get("/stats")
def stats():
    with connect() as conn:
        return PgStore(conn).stats()
