import os

import pytest
from fastapi.testclient import TestClient
from src import main
from src.embed import HashEmbedder
from src.search import best_per_card, rrf, search
from src.store import MemoryStore, build_filters, or_tsquery


def chunker(card_id, text):
    return [(f"{card_id}#c0", 0, text)]


CARDS = [
    {"id": "a", "name": "Ledgerly", "text": "Invoice tracking for freelancers who forget unpaid invoices", "source": "hackernews",
     "url": "https://a", "published_at": "2026-01-01", "niche_tags": ["fintech"]},
    {"id": "b", "name": "StudyBuddy", "text": "Flashcards and spaced repetition for university students", "source": "github",
     "url": "https://b", "published_at": "2025-06-01", "niche_tags": ["education"]},
    {"id": "c", "name": "FocusFlow", "text": "Deep work timer that blocks distracting websites", "source": "producthunt",
     "url": "https://c", "published_at": "2026-03-01", "niche_tags": ["productivity"]},
]


class FakeReranker:
    name = "fake"

    def scores(self, query, texts):
        return [1.0 if "Flashcards" in t else 0.0 for t in texts]


@pytest.fixture
def store():
    return MemoryStore(CARDS, HashEmbedder(), chunker)


def test_rrf_rewards_items_found_by_both():
    a = [{"chunk_id": "x", "card_id": "1"}, {"chunk_id": "y", "card_id": "2"}]
    b = [{"chunk_id": "y", "card_id": "2"}, {"chunk_id": "z", "card_id": "3"}]
    assert [r["chunk_id"] for r in rrf([a, b])][0] == "y"


def test_best_per_card_keeps_first_chunk_of_each_card():
    rows = [{"chunk_id": "a#c1", "card_id": "a"}, {"chunk_id": "a#c0", "card_id": "a"}, {"chunk_id": "b#c0", "card_id": "b"}]
    assert [r["chunk_id"] for r in best_per_card(rows)] == ["a#c1", "b#c0"]


def test_hybrid_finds_relevant_card_with_evidence_ids(store):
    items = search(store, HashEmbedder(), None, "freelancer unpaid invoices", k=2, mode="hybrid")
    assert items[0]["card_id"] == "a" and items[0]["evidence_id"] == "a#c0"
    assert {"evidence_id", "card_id", "quote", "source", "url", "retrieved_at"} <= set(items[0])


def test_reranker_reorders_head(store):
    items = search(store, HashEmbedder(), FakeReranker(), "tool for learning", k=3)
    assert items[0]["card_id"] == "b"


def test_filters_by_source_and_date(store):
    only_gh = search(store, HashEmbedder(), None, "timer invoices flashcards", k=5, filters={"source": "github"}, mode="hybrid")
    assert {i["source"] for i in only_gh} == {"github"}
    recent = search(store, HashEmbedder(), None, "timer invoices flashcards", k=5, filters={"date_from": "2026-01-01"}, mode="hybrid")
    assert {i["card_id"] for i in recent} == {"a", "c"}


def test_unknown_mode_rejected(store):
    with pytest.raises(ValueError):
        search(store, HashEmbedder(), None, "x y", mode="magic")


def test_filter_sql_is_parameterised():
    where, params = build_filters({"source": "github", "niche": "ai'; DROP TABLE cards;--", "date_from": "2026-01-01"})
    assert "DROP" not in where and params[1].startswith("ai'")
    assert where.count("%s") == len(params) == 3


def test_or_tsquery_strips_operators():
    assert or_tsquery("slow & export | !invoice's") == "slow | export | invoice | s"


def test_health():
    assert TestClient(main.app).get("/health").json()["status"] == "ok"


def test_search_rejects_bad_mode(monkeypatch):
    os.environ["EMBEDDER"] = "hash"
    r = TestClient(main.app).post("/search", json={"query": "invoices", "mode": "magic"})
    assert r.status_code == 422
