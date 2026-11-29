"""Scout CLI used by the CronJobs and for on-demand runs.

  python -m src.cli --source hn --max 800
  python -m src.cli --source all --max 600

Each source fails independently: one broken source never stops the others.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from typing import Any, Callable, Iterator

import psycopg

from . import db
from .sources import github, hn, producthunt
from .tools_client import ToolError, fetch

SOURCES: dict[str, Callable[..., Iterator[dict]]] = {"hn": hn.collect, "github": github.collect, "producthunt": producthunt.collect}


def run_source(name: str, max_items: int, conn, fetcher=fetch) -> dict:
    started = time.time()
    result: dict[str, Any] = {"source": name, "added": 0, "dropped": 0, "seen": 0, "error": None}
    batch: list[dict] = []
    try:
        for card in SOURCES[name](fetcher, max_items):
            batch.append(card)
            if len(batch) >= 100:
                a, d = db.insert_cards(conn, batch)
                result["added"] += a
                result["dropped"] += d
                result["seen"] += len(batch)
                batch = []
    except (ToolError, KeyError, ValueError, TypeError) as e:
        result["error"] = str(e)[:300]
    if batch:
        a, d = db.insert_cards(conn, batch)
        result["added"] += a
        result["dropped"] += d
        result["seen"] += len(batch)
    result["seconds"] = round(time.time() - started, 1)
    return result


def main(argv=None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--source", required=True, choices=[*SOURCES, "all"])
    p.add_argument("--max", type=int, default=600)
    a = p.parse_args(argv)
    names = list(SOURCES) if a.source == "all" else [a.source]
    with psycopg.connect(db.dsn()) as conn:
        db.ensure_schema(conn)
        results = [run_source(n, a.max, conn) for n in names]
    print(json.dumps({"ts": datetime.now(timezone.utc).isoformat(), "results": results}))
    return 0 if any(r["error"] is None for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
