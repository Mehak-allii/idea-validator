"""Run storage: Postgres (runs table) in the cluster, in-memory for tests."""
from __future__ import annotations

import json
import os
import threading
import time
from typing import Optional

DDL = """
CREATE TABLE IF NOT EXISTS runs (
  run_id        TEXT PRIMARY KEY,
  kind          TEXT NOT NULL,
  user_id       TEXT NOT NULL,
  idea_id       TEXT,
  version       INT NOT NULL DEFAULT 1,
  parent_run_id TEXT,
  status        TEXT NOT NULL,
  data          JSONB NOT NULL,
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS runs_user_idx ON runs (user_id, created_at DESC);
"""


class MemoryStore:
    def __init__(self) -> None:
        self.runs: dict[str, dict] = {}
        self.lock = threading.Lock()

    def save(self, run: dict) -> None:
        with self.lock:
            self.runs[run["run_id"]] = json.loads(json.dumps(run, default=str))

    def get(self, run_id: str) -> Optional[dict]:
        r = self.runs.get(run_id)
        return json.loads(json.dumps(r)) if r else None

    def list(self, user_id: str, kind: Optional[str] = None) -> list[dict]:
        rs = [r for r in self.runs.values() if r["user_id"] == user_id and (kind is None or r["kind"] == kind)]
        return sorted(rs, key=lambda r: r["created_at"], reverse=True)


class PgStore:
    def __init__(self, dsn: str) -> None:
        import psycopg
        self.psycopg = psycopg
        self.dsn = dsn
        with self.connect() as c:
            c.execute(DDL)

    def connect(self, attempts: int = 5):
        """Connect with retries, so a database restart (a few seconds) does not fail a run or a request."""
        for i in range(attempts):
            try:
                return self.psycopg.connect(self.dsn, connect_timeout=5)
            except self.psycopg.OperationalError:
                if i == attempts - 1:
                    raise
                time.sleep(2 * (i + 1))
        raise RuntimeError("unreachable")

    def save(self, run: dict) -> None:
        with self.connect() as c:
            c.execute(
                "INSERT INTO runs (run_id, kind, user_id, idea_id, version, parent_run_id, status, data) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (run_id) DO UPDATE SET status = EXCLUDED.status, "
                "data = EXCLUDED.data, updated_at = now()",
                (run["run_id"], run["kind"], run["user_id"], run.get("idea_id"), run.get("version", 1),
                 run.get("parent_run_id"), run["status"], json.dumps(run, default=str)))

    def get(self, run_id: str) -> Optional[dict]:
        with self.connect() as c:
            row = c.execute("SELECT data FROM runs WHERE run_id = %s", (run_id,)).fetchone()
        return row[0] if row else None

    def list(self, user_id: str, kind: Optional[str] = None) -> list[dict]:
        sql = "SELECT data FROM runs WHERE user_id = %s" + (" AND kind = %s" if kind else "") + " ORDER BY created_at DESC LIMIT 100"
        with self.connect() as c:
            return [r[0] for r in c.execute(sql, (user_id, kind) if kind else (user_id,)).fetchall()]


def make_store():
    if os.getenv("ORCH_STORE", "postgres") == "memory":
        return MemoryStore()
    dsn = os.getenv("DATABASE_URL") or (
        f"postgresql://{os.getenv('POSTGRES_USER', 'ideas')}:{os.getenv('POSTGRES_PASSWORD', '')}"
        f"@{os.getenv('POSTGRES_HOST', 'postgres')}:{os.getenv('POSTGRES_PORT', '5432')}/{os.getenv('POSTGRES_DB', 'ideas')}")
    return PgStore(dsn)
