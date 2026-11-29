"""Retrieval quality gate (Guide 8.1): fails if quality drops below eval/retrieval/baseline.json."""
import json
import os
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import run_eval  # noqa: E402

BASELINE = json.loads((HERE / "baseline.json").read_text())["hybrid_rerank"]


def test_hybrid_beats_single_methods_in_memory():
    os.environ.setdefault("EMBEDDER", "hash")
    from ingestion.embed import HashEmbedder
    cards, queries = run_eval.load_fixture()
    store = run_eval.MemoryStore(cards, HashEmbedder(), run_eval.chunk_text)
    res = run_eval.metrics(store, HashEmbedder(), None, queries)
    assert res["hybrid"]["recall@5"] >= max(res["vector"]["recall@5"], res["keyword"]["recall@5"]) - 0.05


@pytest.mark.skipif(not os.getenv("DATABASE_URL"), reason="needs Postgres with pgvector (DATABASE_URL)")
def test_retrieval_gate_postgres():
    emb, rr = run_eval.get_embedder(), run_eval.get_reranker()
    res = run_eval.fixture_in_postgres(emb, rr)
    run_eval.print_table({k: v for k, v in res.items() if not k.startswith("_")}, f"gate ({emb.name})")
    got = res["hybrid_rerank"]
    assert res["_ingestion"]["cards"] == 60
    assert got["recall@5"] >= BASELINE["recall@5"], f"recall@5 {got['recall@5']} < baseline {BASELINE['recall@5']}"
    assert got["mrr@10"] >= BASELINE["mrr@10"], f"mrr@10 {got['mrr@10']} < baseline {BASELINE['mrr@10']}"
