"""Knowledge-base schema (cards are shared with M4 scouts; chunks + runs belong to M6/M6i)."""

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

KB_DDL = """
CREATE TABLE IF NOT EXISTS chunks (
  chunk_id    TEXT PRIMARY KEY,
  card_id     TEXT NOT NULL REFERENCES cards(id) ON DELETE CASCADE,
  idx         INT NOT NULL,
  text        TEXT NOT NULL,
  embedding   vector(384) NOT NULL,
  tsv         tsvector GENERATED ALWAYS AS (to_tsvector('english', text)) STORED,
  embed_model TEXT NOT NULL,
  created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS chunks_card_idx ON chunks (card_id);
CREATE INDEX IF NOT EXISTS chunks_tsv_idx ON chunks USING GIN (tsv);
CREATE INDEX IF NOT EXISTS chunks_emb_idx ON chunks USING hnsw (embedding vector_cosine_ops);
CREATE TABLE IF NOT EXISTS ingestion_runs (
  run_id         TEXT PRIMARY KEY,
  started_at     TIMESTAMPTZ NOT NULL,
  finished_at    TIMESTAMPTZ,
  cards_total    INT,
  cards_embedded INT,
  chunks_added   INT,
  cards_skipped  INT,
  embed_model    TEXT
);
"""


def ensure_schema(conn) -> None:
    conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
    conn.execute(CARDS_DDL)
    conn.execute(KB_DDL)
    conn.commit()
