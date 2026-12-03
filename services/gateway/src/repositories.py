"""M2 repositories: users, versioned profiles, sessions. Postgres in the cluster, memory in tests.
Schema changes are numbered SQL migrations in src/migrations, applied once each (schema_migrations)."""
from __future__ import annotations

import json
import os
import threading
import uuid
from pathlib import Path
from typing import Optional

MIGRATIONS = Path(__file__).parent / "migrations"


def dsn() -> str:
    return os.getenv("DATABASE_URL") or (
        f"postgresql://{os.getenv('POSTGRES_USER', 'ideas')}:{os.getenv('POSTGRES_PASSWORD', '')}"
        f"@{os.getenv('POSTGRES_HOST', 'postgres')}:{os.getenv('POSTGRES_PORT', '5432')}/{os.getenv('POSTGRES_DB', 'ideas')}")


class PgRepo:
    def __init__(self) -> None:
        import psycopg
        self.pg = psycopg
        self.migrate()

    def conn(self):
        return self.pg.connect(dsn())

    def migrate(self) -> list[str]:
        applied = []
        with self.conn() as c:
            c.execute("CREATE TABLE IF NOT EXISTS schema_migrations (name TEXT PRIMARY KEY, applied_at TIMESTAMPTZ DEFAULT now())")
            done = {r[0] for r in c.execute("SELECT name FROM schema_migrations").fetchall()}
            for f in sorted(MIGRATIONS.glob("*.sql")):
                if f.name not in done:
                    c.execute(f.read_text())
                    c.execute("INSERT INTO schema_migrations (name) VALUES (%s)", (f.name,))
                    applied.append(f.name)
        return applied

    def create_user(self, username: str, password_hash: str) -> Optional[dict]:
        uid = "u_" + uuid.uuid4().hex[:10]
        with self.conn() as c:
            row = c.execute("INSERT INTO users (user_id, username, password_hash) VALUES (%s,%s,%s) "
                            "ON CONFLICT (username) DO NOTHING RETURNING user_id", (uid, username, password_hash)).fetchone()
        return {"user_id": row[0], "username": username} if row else None

    def user_by_name(self, username: str) -> Optional[dict]:
        with self.conn() as c:
            row = c.execute("SELECT user_id, username, password_hash FROM users WHERE username = %s", (username,)).fetchone()
        return dict(zip(["user_id", "username", "password_hash"], row)) if row else None

    def latest_profile(self, user_id: str) -> Optional[dict]:
        with self.conn() as c:
            row = c.execute("SELECT version, data FROM profiles WHERE user_id = %s ORDER BY version DESC LIMIT 1", (user_id,)).fetchone()
        return {"version": row[0], **row[1]} if row else None

    def save_profile(self, user_id: str, data: dict) -> int:
        with self.conn() as c:
            v = c.execute("SELECT coalesce(max(version), 0) + 1 FROM profiles WHERE user_id = %s", (user_id,)).fetchone()[0]
            c.execute("INSERT INTO profiles (user_id, version, data) VALUES (%s,%s,%s)", (user_id, v, json.dumps(data)))
        return int(v)

    def touch_session(self, session_id: str, user_id: str) -> None:
        with self.conn() as c:
            c.execute("INSERT INTO sessions (session_id, user_id) VALUES (%s,%s) ON CONFLICT (session_id) "
                      "DO UPDATE SET last_seen = now()", (session_id, user_id))

    def ping(self) -> None:
        with self.conn() as c:
            c.execute("SELECT 1")


class MemoryRepo:
    def __init__(self) -> None:
        self.users: dict[str, dict] = {}
        self.profiles: dict[str, list[dict]] = {}
        self.sessions: dict[str, str] = {}
        self.lock = threading.Lock()

    def migrate(self) -> list[str]:
        return []

    def create_user(self, username: str, password_hash: str) -> Optional[dict]:
        with self.lock:
            if username in self.users:
                return None
            u = {"user_id": "u_" + uuid.uuid4().hex[:10], "username": username, "password_hash": password_hash}
            self.users[username] = u
            return {"user_id": u["user_id"], "username": username}

    def user_by_name(self, username: str) -> Optional[dict]:
        return self.users.get(username)

    def latest_profile(self, user_id: str) -> Optional[dict]:
        ps = self.profiles.get(user_id)
        return ps[-1] if ps else None

    def save_profile(self, user_id: str, data: dict) -> int:
        ps = self.profiles.setdefault(user_id, [])
        ps.append({"version": len(ps) + 1, **data})
        return len(ps)

    def touch_session(self, session_id: str, user_id: str) -> None:
        self.sessions[session_id] = user_id

    def ping(self) -> None:
        return None


def make_repo():
    return MemoryRepo() if os.getenv("GATEWAY_STORE", "postgres") == "memory" else PgRepo()
