"""Retrieval quality for M6 (hand-written queries, not "testing by eye").

  python eval/retrieval/run_eval.py --fixture-memory           quick check, no database (in-memory store)
  python eval/retrieval/run_eval.py --fixture                  60-card fixture in Postgres (DATABASE_URL); used by the CI gate
  python eval/retrieval/run_eval.py --live --out judge.csv     top 5 per real query from the live KB, for human judging
  python eval/retrieval/run_eval.py --score judge.csv          precision@5 / hit@5 / MRR from your judgments

Every mode prints a table comparing vector, keyword, hybrid and hybrid+rerank.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "services" / "kb"))
sys.path.insert(0, str(ROOT / "jobs" / "ingestion"))

from ingestion.chunk import chunk_text  # noqa: E402
from src.embed import get_embedder  # noqa: E402
from src.rerank import get_reranker  # noqa: E402
from src.search import MODES, search  # noqa: E402
from src.store import MemoryStore, PgStore  # noqa: E402

SCHEMA = "retrieval_eval"


def load_fixture() -> tuple[list[dict], list[dict]]:
    cards = [json.loads(line) for line in (HERE / "fixture_cards.jsonl").read_text().splitlines() if line.strip()]
    queries = json.loads((HERE / "queries_fixture.json").read_text())["queries"]
    return cards, queries


def metrics(store, embedder, reranker, queries: list[dict]) -> dict:
    out = {}
    for mode in MODES:
        rec, mrr = [], []
        for q in queries:
            got = [i["card_id"] for i in search(store, embedder, reranker, q["query"], k=10, mode=mode)]
            rel = set(q["relevant"])
            rec.append(len(rel & set(got[:5])) / len(rel))
            rank = next((n for n, c in enumerate(got, 1) if c in rel), None)
            mrr.append(1 / rank if rank else 0.0)
        out[mode] = {"recall@5": round(sum(rec) / len(rec), 3), "mrr@10": round(sum(mrr) / len(mrr), 3)}
    return out


def print_table(res: dict, title: str) -> None:
    print(f"\n{title}\n{'mode':<15}{'recall@5':>10}{'mrr@10':>10}")
    for mode, m in res.items():
        print(f"{mode:<15}{m['recall@5']:>10.3f}{m['mrr@10']:>10.3f}")


def fixture_in_postgres(embedder, reranker) -> dict:
    import psycopg
    from ingestion.ingest import embed_pending, load_snapshot
    from ingestion.schema import ensure_schema
    from pgvector.psycopg import register_vector

    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
        conn.execute(f"DROP SCHEMA IF EXISTS {SCHEMA} CASCADE")
        conn.execute(f"CREATE SCHEMA {SCHEMA}")
        conn.execute(f"SET search_path TO {SCHEMA}, public")
        conn.commit()
        ensure_schema(conn)
        register_vector(conn)
        load_snapshot(conn, str(HERE / "fixture_cards.jsonl"))
        stats = embed_pending(conn, embedder)
        again = embed_pending(conn, embedder)
        assert again["chunks_added"] == 0, "ingestion must be repeatable without duplicates"
        _, queries = load_fixture()
        res = metrics(PgStore(conn), embedder, reranker, queries)
        conn.execute(f"DROP SCHEMA {SCHEMA} CASCADE")
        conn.commit()
    res["_ingestion"] = {"cards": stats["cards_total"], "chunks": stats["chunks_added"]}
    return res


def save(res: dict, name: str) -> Path:
    out = ROOT / "eval" / "results" / f"{name}-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S')}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(res, indent=1))
    return out


def live(out_csv: str, embedder, reranker) -> None:
    """Writes <out>_results.csv (top 5 per query per mode) and <out> (each query+card once, to judge)."""
    import psycopg
    from pgvector.psycopg import register_vector
    queries = json.loads((HERE / "queries.json").read_text())["queries"]
    results_csv = out_csv.replace(".csv", "_results.csv")
    pairs: dict[tuple[str, str], dict] = {}
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn, open(results_csv, "w", newline="") as f:
        register_vector(conn)
        w = csv.writer(f)
        w.writerow(["query", "mode", "rank", "card_id"])
        for q in queries:
            for mode in MODES:
                for rank, item in enumerate(search(PgStore(conn), embedder, reranker, q, k=5, mode=mode), 1):
                    w.writerow([q, mode, rank, item["card_id"]])
                    pairs.setdefault((q, item["card_id"]), item)
    with open(out_csv, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["query", "card_id", "name", "summary", "source", "url", "relevant (1/0)"])
        for (q, cid), item in pairs.items():
            w.writerow([q, cid, item["name"], item["quote"][:160], item["source"], item["url"], ""])
    print(f"wrote {out_csv} ({len(pairs)} rows to judge) and {results_csv}")
    print(f"fill the last column of {out_csv} with 1 or 0, then run: --score {out_csv}")


def score(judge_csv: str) -> dict:
    judged = {(r["query"], r["card_id"]): r["relevant (1/0)"].strip()
              for r in csv.DictReader(open(judge_csv, newline="", encoding="utf-8-sig"))}
    results = list(csv.DictReader(open(judge_csv.replace(".csv", "_results.csv"), newline="", encoding="utf-8-sig")))
    res = {}
    for mode in MODES:
        by_q: dict[str, list[int]] = {}
        for r in results:
            if r["mode"] == mode:
                by_q.setdefault(r["query"], []).append(1 if judged.get((r["query"], r["card_id"])) == "1" else 0)
        if not by_q:
            continue
        p5 = [sum(v[:5]) / 5 for v in by_q.values()]
        hit = [1.0 if any(v[:5]) else 0.0 for v in by_q.values()]
        mrr = [next((1 / n for n, x in enumerate(v, 1) if x), 0.0) for v in by_q.values()]
        res[mode] = {"precision@5": round(sum(p5) / len(p5), 3), "hit@5": round(sum(hit) / len(hit), 3),
                     "mrr@5": round(sum(mrr) / len(mrr), 3), "queries": len(by_q)}
    unjudged = sum(1 for v in judged.values() if v not in ("0", "1"))
    print(f"{'mode':<15}{'precision@5':>12}{'hit@5':>8}{'mrr@5':>8}")
    for mode, m in res.items():
        print(f"{mode:<15}{m['precision@5']:>12.3f}{m['hit@5']:>8.3f}{m['mrr@5']:>8.3f}")
    if unjudged:
        print(f"warning: {unjudged} rows not judged (counted as not relevant)")
    return res


def main() -> int:
    p = argparse.ArgumentParser()
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--fixture-memory", action="store_true")
    g.add_argument("--fixture", action="store_true")
    g.add_argument("--live", action="store_true")
    g.add_argument("--score")
    p.add_argument("--out", default="eval/results/live_judgments.csv")
    a = p.parse_args()
    if a.score:
        save(score(a.score), "retrieval-live-scored")
        return 0
    embedder, reranker = get_embedder(), get_reranker()
    if a.fixture_memory:
        cards, queries = load_fixture()
        res = metrics(MemoryStore(cards, embedder, chunk_text), embedder, reranker, queries)
        print_table(res, f"Fixture, in-memory store ({embedder.name})")
    elif a.fixture:
        res = fixture_in_postgres(embedder, reranker)
        print_table({k: v for k, v in res.items() if not k.startswith("_")}, f"Fixture in Postgres ({embedder.name})")
        print("saved", save(res, "retrieval-fixture"))
    else:
        live(a.out, embedder, reranker)
    return 0


if __name__ == "__main__":
    sys.exit(main())
