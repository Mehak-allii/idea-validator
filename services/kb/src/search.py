"""Hybrid retrieval: vector + keyword candidates, fused with Reciprocal Rank Fusion, then reranked.

Modes (for the retrieval comparison table): vector | keyword | hybrid | hybrid_rerank (default).
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from .store import iso

MODES = ("vector", "keyword", "hybrid", "hybrid_rerank")


def rrf(ranked_lists: list[list[dict]], k: int = 60) -> list[dict]:
    """Reciprocal Rank Fusion: score = sum 1/(k + rank). Robust to different score scales."""
    scores: dict[str, float] = {}
    rows: dict[str, dict] = {}
    for lst in ranked_lists:
        for rank, row in enumerate(lst, start=1):
            cid = row["chunk_id"]
            scores[cid] = scores.get(cid, 0.0) + 1.0 / (k + rank)
            rows.setdefault(cid, row)
    return [{**rows[c], "score": s} for c, s in sorted(scores.items(), key=lambda kv: -kv[1])]


def best_per_card(rows: list[dict]) -> list[dict]:
    seen, out = set(), []
    for r in rows:
        if r["card_id"] not in seen:
            seen.add(r["card_id"])
            out.append(r)
    return out


def search(store, embedder, reranker, query: str, k: int = 10, filters: Optional[dict] = None,
           mode: str = "hybrid_rerank", n_candidates: int = 40, n_rerank: int = 25) -> list[dict]:
    if mode not in MODES:
        raise ValueError(f"mode must be one of {MODES}")
    lists = []
    if mode != "keyword":
        lists.append(store.vector_candidates(embedder.embed_query(query), n_candidates, filters))
    if mode != "vector":
        lists.append(store.keyword_candidates(query, n_candidates, filters))
    fused = best_per_card(rrf(lists) if len(lists) > 1 else lists[0])
    if mode == "hybrid_rerank" and reranker is not None and fused:
        head, tail = fused[:n_rerank], fused[n_rerank:]
        scores = reranker.scores(query, [f"{r['name']}. {r['text']}" for r in head])
        head = [{**r, "score": s} for r, s in sorted(zip(head, scores), key=lambda x: -x[1])]
        fused = head + tail
    now = datetime.now(timezone.utc).isoformat()
    return [{
        "evidence_id": r["chunk_id"], "card_id": r["card_id"], "name": r["name"],
        "quote": r["text"][:300], "source": r["source"], "url": r["url"],
        "published_at": iso(r.get("published_at")), "niche_tags": list(r.get("niche_tags") or []),
        "score": round(float(r["score"]), 6), "retrieved_at": now,
    } for r in fused[:k]]
