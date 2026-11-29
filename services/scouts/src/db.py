"""Write idea cards to Postgres (M2 database). Duplicates are dropped by URL."""
from __future__ import annotations

import os

import psycopg

CARDS_DDL = """
CREATE TABLE IF NOT EXISTS cards (
  id            TEXT PRIMARY KEY,
  name          TEXT NOT NULL,
  summary       TEXT NOT NULL DEFAULT '',
  problem       TEXT NOT NULL DEFAULT '',
  customer      TEXT NOT NULL DEFAULT '',
  niche_tags    TEXT[] NOT NULL DEFAULT '{}',
  stage         TEXT NOT NULL DEFAULT 'unknown',
  funding_usd   BIGINT,
  source        TEXT NOT NULL,
  url           TEXT NOT NULL UNIQUE,
  published_at  DATE,
  fetched_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  text          TEXT NOT NULL,
  content_hash  TEXT,
  embedded_hash TEXT
);
CREATE INDEX IF NOT EXISTS cards_source_idx ON cards (source);
CREATE INDEX IF NOT EXISTS cards_published_idx ON cards (published_at);
"""

INSERT_SQL = """
INSERT INTO cards (id, name, summary, problem, customer, niche_tags, stage, funding_usd, source, url,
                   published_at, fetched_at, text, content_hash)
VALUES (%(id)s, %(name)s, %(summary)s, %(problem)s, %(customer)s, %(niche_tags)s, %(stage)s, %(funding_usd)s,
        %(source)s, %(url)s, %(published_at)s, %(fetched_at)s, %(text)s, md5(%(text)s))
ON CONFLICT DO NOTHING
"""


def dsn() -> str:
    if os.getenv("DATABASE_URL"):
        return os.environ["DATABASE_URL"]
    return (f"postgresql://{os.getenv('POSTGRES_USER', 'ideas')}:{os.getenv('POSTGRES_PASSWORD', '')}"
            f"@{os.getenv('POSTGRES_HOST', 'postgres')}:{os.getenv('POSTGRES_PORT', '5432')}/{os.getenv('POSTGRES_DB', 'ideas')}")


def ensure_schema(conn: psycopg.Connection) -> None:
    conn.execute(CARDS_DDL)
    conn.commit()


def insert_cards(conn: psycopg.Connection, cards: list[dict]) -> tuple[int, int]:
    """Returns (added, dropped_as_duplicates)."""
    added = 0
    with conn.cursor() as cur:
        for c in cards:
            cur.execute(INSERT_SQL, c)
            added += cur.rowcount
    conn.commit()
    return added, len(cards) - added
