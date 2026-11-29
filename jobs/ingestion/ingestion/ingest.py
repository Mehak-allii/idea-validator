"""M6i Ingestion job: cards -> chunks -> embeddings -> index. Repeatable without duplicates.

  python -m ingestion.ingest                              embed every new or changed card
  python -m ingestion.ingest --load-snapshot cards.jsonl.gz   load a card snapshot first
  python -m ingestion.ingest --export-snapshot cards.jsonl.gz write all cards to a snapshot

A card is (re)embedded only when md5(text) differs from its embedded_hash, so
running the job twice adds nothing the second time.
"""
from __future__ import annotations

import argparse
import gzip
import json
import os
import sys
import uuid
from datetime import date, datetime, timezone
from typing import Any

import psycopg

from .chunk import chunk_text
from .embed import Embedder, get_embedder
from .schema import ensure_schema

INSERT_CARD = """
INSERT INTO cards (id, name, summary, problem, customer, niche_tags, stage, funding_usd, source, url,
                   published_at, fetched_at, text, content_hash)
VALUES (%(id)s, %(name)s, %(summary)s, %(problem)s, %(customer)s, %(niche_tags)s, %(stage)s, %(funding_usd)s,
        %(source)s, %(url)s, %(published_at)s, %(fetched_at)s, %(text)s, md5(%(text)s))
ON CONFLICT DO NOTHING
"""
CARD_FIELDS = ["id", "name", "summary", "problem", "customer", "niche_tags", "stage", "funding_usd",
               "source", "url", "published_at", "fetched_at", "text"]


def dsn() -> str:
    if os.getenv("DATABASE_URL"):
        return os.environ["DATABASE_URL"]
    return (f"postgresql://{os.getenv('POSTGRES_USER', 'ideas')}:{os.getenv('POSTGRES_PASSWORD', '')}"
            f"@{os.getenv('POSTGRES_HOST', 'postgres')}:{os.getenv('POSTGRES_PORT', '5432')}/{os.getenv('POSTGRES_DB', 'ideas')}")


def register(conn: psycopg.Connection) -> None:
    from pgvector.psycopg import register_vector
    register_vector(conn)


def load_snapshot(conn: psycopg.Connection, path: str) -> tuple[int, int]:
    """Insert cards from a .jsonl or .jsonl.gz file. Returns (added, dropped_duplicates)."""
    opener = gzip.open if path.endswith(".gz") else open
    added = total = 0
    with opener(path, "rt", encoding="utf-8") as f, conn.cursor() as cur:
        for line in f:
            if not line.strip():
                continue
            card = json.loads(line)
            row: dict[str, Any] = {k: card.get(k) for k in CARD_FIELDS}
            row["niche_tags"] = row["niche_tags"] or []
            row["summary"] = row["summary"] or ""
            row["problem"] = row["problem"] or ""
            row["customer"] = row["customer"] or ""
            row["stage"] = row["stage"] or "unknown"
            row["fetched_at"] = row["fetched_at"] or datetime.now(timezone.utc).isoformat()
            cur.execute(INSERT_CARD, row)
            added += cur.rowcount
            total += 1
    conn.commit()
    return added, total - added


def export_snapshot(conn: psycopg.Connection, path: str) -> int:
    n = 0
    with gzip.open(path, "wt", encoding="utf-8") as f, conn.cursor() as cur:
        cur.execute(f"SELECT {', '.join(CARD_FIELDS)} FROM cards ORDER BY id")
        for row in cur:
            card = dict(zip(CARD_FIELDS, row))
            for k, v in card.items():
                if isinstance(v, (date, datetime)):
                    card[k] = v.isoformat()
            f.write(json.dumps(card, ensure_ascii=False) + "\n")
            n += 1
    return n


def embed_pending(conn: psycopg.Connection, embedder: Embedder, batch: int = 64) -> dict:
    run_id = "ing_" + uuid.uuid4().hex[:10]
    started = datetime.now(timezone.utc)
    stats: dict[str, Any] = {"run_id": run_id, "cards_embedded": 0, "chunks_added": 0, "cards_skipped": 0}
    total = conn.execute("SELECT count(*) FROM cards").fetchone()[0]  # type: ignore[index]
    while True:
        rows = conn.execute(
            "SELECT id, text FROM cards WHERE embedded_hash IS DISTINCT FROM md5(text) ORDER BY id LIMIT %s",
            (batch,)).fetchall()
        if not rows:
            break
        chunk_rows: list[tuple[str, str, int, str]] = []
        empty_ids: list[str] = []
        for card_id, text in rows:
            pieces = chunk_text(card_id, text or "")
            if not pieces:
                empty_ids.append(card_id)
            chunk_rows.extend((card_id, *p) for p in pieces)
        vectors = embedder.embed_passages([c[3] for c in chunk_rows]) if chunk_rows else []
        ids = [r[0] for r in rows]
        with conn.cursor() as cur:
            cur.execute("DELETE FROM chunks WHERE card_id = ANY(%s)", (ids,))
            for (card_id, chunk_id, idx, text), vec in zip(chunk_rows, vectors):
                cur.execute(
                    "INSERT INTO chunks (chunk_id, card_id, idx, text, embedding, embed_model) "
                    "VALUES (%s, %s, %s, %s, %s, %s)", (chunk_id, card_id, idx, text, vec, embedder.name))
            cur.execute("UPDATE cards SET embedded_hash = md5(text) WHERE id = ANY(%s)", (ids,))
        conn.commit()
        stats["cards_embedded"] += len(ids) - len(empty_ids)
        stats["cards_skipped"] += len(empty_ids)
        stats["chunks_added"] += len(chunk_rows)
    conn.execute(
        "INSERT INTO ingestion_runs (run_id, started_at, finished_at, cards_total, cards_embedded, chunks_added, "
        "cards_skipped, embed_model) VALUES (%s, %s, now(), %s, %s, %s, %s, %s)",
        (run_id, started, total, stats["cards_embedded"], stats["chunks_added"], stats["cards_skipped"], embedder.name))
    conn.commit()
    stats["cards_total"] = total
    return stats


def main(argv=None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--load-snapshot")
    p.add_argument("--export-snapshot")
    p.add_argument("--batch", type=int, default=64)
    a = p.parse_args(argv)
    with psycopg.connect(dsn()) as conn:
        ensure_schema(conn)
        register(conn)
        out: dict[str, Any] = {}
        if a.load_snapshot:
            out["snapshot_added"], out["snapshot_dropped"] = load_snapshot(conn, a.load_snapshot)
        if a.export_snapshot:
            out["exported"] = export_snapshot(conn, a.export_snapshot)
        else:
            out.update(embed_pending(conn, get_embedder(), a.batch))
    print(json.dumps(out, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
