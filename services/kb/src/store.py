"""Candidate retrieval from Postgres (pgvector + full-text), plus an in-memory store for tests."""
from __future__ import annotations

import math
import re
from collections import Counter
from datetime import date
from typing import Any, Optional

import numpy as np

WORD_RE = re.compile(r"[a-z0-9]+")
COLS = "ch.chunk_id, ch.card_id, ch.text, c.name, c.source, c.url, c.published_at, c.niche_tags"


def build_filters(filters: Optional[dict]) -> tuple[str, list[Any]]:
    """Filters by source, niche and date. Values are always passed as parameters."""
    clauses, params = ["TRUE"], []
    f = filters or {}
    if f.get("source"):
        srcs = f["source"] if isinstance(f["source"], list) else [f["source"]]
        clauses.append("c.source = ANY(%s)")
        params.append(srcs)
    if f.get("niche"):
        clauses.append("%s = ANY(c.niche_tags)")
        params.append(f["niche"])
    if f.get("date_from"):
        clauses.append("c.published_at >= %s")
        params.append(f["date_from"])
    if f.get("date_to"):
        clauses.append("c.published_at <= %s")
        params.append(f["date_to"])
    return " AND ".join(clauses), params


def or_tsquery(query: str) -> str:
    """'slow invoice export' -> 'slow | invoice | export' (any word may match; ranking decides)."""
    return " | ".join(list(dict.fromkeys(WORD_RE.findall(query.lower())))[:20])


def _row(r: tuple, score: float) -> dict:
    keys = ["chunk_id", "card_id", "text", "name", "source", "url", "published_at", "niche_tags"]
    d = dict(zip(keys, r))
    d["score"] = float(score)
    return d


class PgStore:
    def __init__(self, conn):
        self.conn = conn

    def vector_candidates(self, qvec: np.ndarray, n: int, filters: Optional[dict] = None) -> list[dict]:
        where, params = build_filters(filters)
        sql = (f"SELECT {COLS}, 1 - (ch.embedding <=> %s) AS score FROM chunks ch JOIN cards c ON c.id = ch.card_id "
               f"WHERE {where} ORDER BY ch.embedding <=> %s LIMIT %s")
        rows = self.conn.execute(sql, [qvec, *params, qvec, n]).fetchall()
        return [_row(r[:-1], r[-1]) for r in rows]

    def keyword_candidates(self, query: str, n: int, filters: Optional[dict] = None) -> list[dict]:
        tsq = or_tsquery(query)
        if not tsq:
            return []
        where, params = build_filters(filters)
        sql = (f"SELECT {COLS}, ts_rank_cd(ch.tsv, q) AS score FROM chunks ch JOIN cards c ON c.id = ch.card_id, "
               f"to_tsquery('english', %s) q WHERE ch.tsv @@ q AND {where} ORDER BY score DESC LIMIT %s")
        rows = self.conn.execute(sql, [tsq, *params, n]).fetchall()
        return [_row(r[:-1], r[-1]) for r in rows]

    def stats(self) -> dict:
        q = self.conn.execute
        by_source = q("SELECT source, count(*), max(fetched_at), max(published_at) FROM cards GROUP BY source").fetchall()
        niches = q("SELECT tag, count(*) FROM cards, unnest(niche_tags) tag GROUP BY tag ORDER BY 2 DESC").fetchall()
        totals = q("SELECT (SELECT count(*) FROM cards), (SELECT count(*) FROM chunks), "
                   "(SELECT count(*) FROM cards WHERE embedded_hash IS DISTINCT FROM md5(text))").fetchone()
        last_run = q("SELECT run_id, finished_at, cards_embedded, chunks_added, embed_model FROM ingestion_runs "
                     "ORDER BY finished_at DESC NULLS LAST LIMIT 1").fetchone()
        return {
            "cards": totals[0], "chunks": totals[1], "cards_not_embedded": totals[2],
            "sources": [{"source": s, "cards": n, "last_fetched": str(f), "newest_published": str(p)}
                        for s, n, f, p in by_source],
            "niche_coverage": {t: n for t, n in niches},
            "last_ingestion": None if not last_run else dict(zip(
                ["run_id", "finished_at", "cards_embedded", "chunks_added", "embed_model"], map(str, last_run))),
        }


class MemoryStore:
    """Same interface as PgStore, in memory (cosine + BM25). Used by unit tests and quick local checks."""

    def __init__(self, cards: list[dict], embedder, chunker):
        self.rows: list[dict] = []
        for c in cards:
            for chunk_id, _idx, text in chunker(c["id"], c["text"]):
                self.rows.append({"chunk_id": chunk_id, "card_id": c["id"], "text": text, "name": c["name"],
                                  "source": c["source"], "url": c["url"], "published_at": c.get("published_at"),
                                  "niche_tags": c.get("niche_tags", [])})
        self.vecs = np.stack(embedder.embed_passages([r["text"] for r in self.rows])) if self.rows else np.zeros((0, 1))
        self.docs = [WORD_RE.findall(r["text"].lower()) for r in self.rows]
        self.df = Counter(w for d in self.docs for w in set(d))
        self.avgdl = sum(map(len, self.docs)) / max(1, len(self.docs))

    def _ok(self, r: dict, f: Optional[dict]) -> bool:
        f = f or {}
        srcs = f.get("source")
        if srcs and r["source"] not in (srcs if isinstance(srcs, list) else [srcs]):
            return False
        if f.get("niche") and f["niche"] not in r["niche_tags"]:
            return False
        pub = str(r.get("published_at") or "")
        if f.get("date_from") and pub < str(f["date_from"]):
            return False
        if f.get("date_to") and pub > str(f["date_to"]):
            return False
        return True

    def vector_candidates(self, qvec, n, filters=None):
        sims = self.vecs @ qvec if len(self.rows) else []
        order = np.argsort(-np.asarray(sims))
        return [{**self.rows[i], "score": float(sims[i])} for i in order if self._ok(self.rows[i], filters)][:n]

    def keyword_candidates(self, query, n, filters=None, k1=1.5, b=0.75):
        terms = list(dict.fromkeys(WORD_RE.findall(query.lower())))
        N = len(self.docs)
        out = []
        for i, d in enumerate(self.docs):
            if not self._ok(self.rows[i], filters):
                continue
            tf = Counter(d)
            s = 0.0
            for t in terms:
                if tf[t]:
                    idf = math.log(1 + (N - self.df[t] + 0.5) / (self.df[t] + 0.5))
                    s += idf * tf[t] * (k1 + 1) / (tf[t] + k1 * (1 - b + b * len(d) / self.avgdl))
            if s > 0:
                out.append({**self.rows[i], "score": s})
        return sorted(out, key=lambda r: -r["score"])[:n]


def iso(v: Any) -> Optional[str]:
    return v.isoformat() if isinstance(v, date) else (str(v) if v else None)
