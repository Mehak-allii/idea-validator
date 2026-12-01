"""M7 Niche and Trend Analyst: named niches, monthly trend (rising/flat/saturated), gap list."""
from __future__ import annotations

import os

import psycopg
from fastapi import FastAPI, HTTPException

from .trends import build_niches, gaps, last_months

SERVICE = "analyst"
app = FastAPI(title="M7 Niche and Trend Analyst")


def dsn() -> str:
    return os.getenv("DATABASE_URL") or (
        f"postgresql://{os.getenv('POSTGRES_USER', 'ideas')}:{os.getenv('POSTGRES_PASSWORD', '')}"
        f"@{os.getenv('POSTGRES_HOST', 'postgres')}:{os.getenv('POSTGRES_PORT', '5432')}/{os.getenv('POSTGRES_DB', 'ideas')}")


def load() -> list[dict]:
    months = last_months(12)
    with psycopg.connect(dsn()) as c:
        rows = c.execute(
            "SELECT tag, to_char(published_at, 'YYYY-MM'), count(*) FROM cards, unnest(niche_tags) tag "
            "WHERE published_at >= %s::date GROUP BY 1, 2", (months[0] + "-01",)).fetchall()
        src_rows = c.execute("SELECT tag, source, count(*) FROM cards, unnest(niche_tags) tag GROUP BY 1, 2").fetchall()
    by_source: dict[str, dict[str, int]] = {}
    for tag, source, n in src_rows:
        by_source.setdefault(tag, {})[source] = int(n)
    return build_niches(rows, months, by_source)


@app.get("/health")
def health():
    return {"status": "ok", "service": SERVICE}


@app.get("/ready")
def ready():
    return {"status": "ready", "service": SERVICE, "version": os.getenv("APP_VERSION", "dev")}


@app.get("/niches")
def niches():
    return {"niches": load()}


@app.get("/niches/{name}")
def niche(name: str):
    for n in load():
        if n["niche"] == name:
            return n
    raise HTTPException(404, f"unknown niche {name}")


@app.get("/gaps")
def gap_list(top: int = 8):
    return {"gaps": gaps(load(), top)}
