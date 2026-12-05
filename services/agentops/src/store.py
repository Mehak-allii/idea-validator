"""Trace and report storage: Postgres in the cluster, in-memory for tests."""
from __future__ import annotations

import json
import os
import threading
from typing import Any, Optional

DDL = """
CREATE TABLE IF NOT EXISTS traces (
  id       BIGSERIAL PRIMARY KEY,
  run_id   TEXT NOT NULL,
  seq      INT NOT NULL,
  kind     TEXT,
  step     TEXT NOT NULL,
  status   TEXT NOT NULL,
  ts       TIMESTAMPTZ NOT NULL DEFAULT now(),
  event    JSONB NOT NULL
);
CREATE INDEX IF NOT EXISTS traces_run_idx ON traces (run_id, seq);
CREATE INDEX IF NOT EXISTS traces_ts_idx ON traces (ts DESC);
CREATE TABLE IF NOT EXISTS eval_reports (
  id       BIGSERIAL PRIMARY KEY,
  kind     TEXT NOT NULL,
  created  TIMESTAMPTZ NOT NULL DEFAULT now(),
  report   JSONB NOT NULL
);
"""


class MemoryStore:
    def __init__(self) -> None:
        self.events: list[dict] = []
        self.reports: list[dict] = []
        self.lock = threading.Lock()

    def add(self, e: dict) -> None:
        with self.lock:
            self.events.append(e)

    def run(self, run_id: str) -> list[dict]:
        return sorted((e for e in self.events if e["run_id"] == run_id), key=lambda e: e.get("seq", 0))

    def recent(self, limit_runs: int = 500) -> list[dict]:
        ids: list[str] = []
        for e in reversed(self.events):
            if e["run_id"] not in ids:
                ids.append(e["run_id"])
        keep = set(ids[:limit_runs])
        return [e for e in self.events if e["run_id"] in keep]

    def add_report(self, kind: str, report: dict) -> None:
        self.reports.append({"kind": kind, "report": report})

    def latest_report(self, kind: str) -> Optional[dict]:
        return next((r["report"] for r in reversed(self.reports) if r["kind"] == kind), None)

    def kb_stats(self) -> Optional[dict]:
        return None


class PgStore:
    def __init__(self, dsn: str) -> None:
        import psycopg
        self.psycopg, self.dsn = psycopg, dsn
        with psycopg.connect(dsn) as c:
            c.execute(DDL)

    def add(self, e: dict) -> None:
        with self.psycopg.connect(self.dsn) as c:
            c.execute("INSERT INTO traces (run_id, seq, kind, step, status, event) VALUES (%s,%s,%s,%s,%s,%s)",
                      (e["run_id"], e.get("seq", 0), e.get("kind"), e["step"], e["status"], json.dumps(e, default=str)))

    def run(self, run_id: str) -> list[dict]:
        with self.psycopg.connect(self.dsn) as c:
            return [r[0] for r in c.execute("SELECT event FROM traces WHERE run_id = %s ORDER BY seq, id", (run_id,))]

    def recent(self, limit_runs: int = 500) -> list[dict]:
        sql = ("SELECT event FROM traces WHERE run_id IN (SELECT run_id FROM traces GROUP BY run_id "
               "ORDER BY max(id) DESC LIMIT %s) ORDER BY id")
        with self.psycopg.connect(self.dsn) as c:
            return [r[0] for r in c.execute(sql, (limit_runs,))]

    def add_report(self, kind: str, report: dict) -> None:
        with self.psycopg.connect(self.dsn) as c:
            c.execute("INSERT INTO eval_reports (kind, report) VALUES (%s,%s)", (kind, json.dumps(report, default=str)))

    def kb_stats(self) -> Optional[dict]:
        try:
            with self.psycopg.connect(self.dsn) as c:
                return kb_stats_from(c)
        except self.psycopg.Error:
            return None   # knowledge base tables not there yet

    def latest_report(self, kind: str) -> Optional[dict[str, Any]]:
        with self.psycopg.connect(self.dsn) as c:
            row = c.execute("SELECT report FROM eval_reports WHERE kind = %s ORDER BY id DESC LIMIT 1", (kind,)).fetchone()
        return row[0] if row else None


KB_SQL = {
    "by_source": "SELECT source, count(*) FROM cards GROUP BY source ORDER BY 2 DESC",
    "freshness": ("SELECT count(*), max(fetched_at), count(*) FILTER (WHERE fetched_at > now() - interval '7 days'), "
                  "max(published_at) FROM cards"),
    "last_ingest": ("SELECT started_at, finished_at, cards_total, cards_embedded, chunks_added FROM ingestion_runs "
                    "ORDER BY started_at DESC LIMIT 1"),
    "niches": ("SELECT tag, count(*) FILTER (WHERE fetched_at > now() - interval '7 days') AS recent, "
               "count(*) FILTER (WHERE fetched_at <= now() - interval '7 days') AS older "
               "FROM cards, unnest(niche_tags) AS tag GROUP BY tag ORDER BY count(*) DESC LIMIT 12"),
}


def kb_stats_from(conn) -> dict:
    """Data freshness and niche coverage of the knowledge base (read from M6i's tables)."""
    total, newest, week, newest_pub = conn.execute(KB_SQL["freshness"]).fetchone()
    last = conn.execute(KB_SQL["last_ingest"]).fetchone()
    return {
        "cards": total, "cards_last_7_days": week,
        "newest_fetch": newest.isoformat(timespec="minutes") if newest else None,
        "newest_published": str(newest_pub) if newest_pub else None,
        "by_source": {src: n for src, n in conn.execute(KB_SQL["by_source"])},
        "last_ingestion": None if not last else {"started": last[0].isoformat(timespec="minutes"),
                                                 "finished": last[1].isoformat(timespec="minutes") if last[1] else None,
                                                 "cards_total": last[2], "cards_embedded": last[3], "chunks_added": last[4]},
        "niche_coverage": [{"niche": t, "recent_7d": r, "older": o} for t, r, o in conn.execute(KB_SQL["niches"])],
    }


def make_store():
    if os.getenv("AGENTOPS_STORE", "postgres") == "memory":
        return MemoryStore()
    dsn = os.getenv("DATABASE_URL") or (
        f"postgresql://{os.getenv('POSTGRES_USER', 'ideas')}:{os.getenv('POSTGRES_PASSWORD', '')}"
        f"@{os.getenv('POSTGRES_HOST', 'postgres')}:{os.getenv('POSTGRES_PORT', '5432')}/{os.getenv('POSTGRES_DB', 'ideas')}")
    return PgStore(dsn)
