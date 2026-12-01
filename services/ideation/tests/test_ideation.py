import pytest
from fastapi.testclient import TestClient
from src import agents, clients, main

GAPS = [{"niche": "education", "gap_score": 3.1, "trend": "rising"}, {"niche": "fintech", "gap_score": 2.0, "trend": "flat"}]
PROFILE = {"goal": "portfolio", "hours_per_week": 10, "weeks_available": 12, "team_size": 2, "skills": ["python", "react"]}


def ev(i, source="github", name="StudyBuddy"):
    return {"evidence_id": f"card_{i}#c0", "card_id": f"card_{i}", "name": name, "quote": "flashcards for students", "source": source}


@pytest.fixture(autouse=True)
def fake(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "fake")


def test_idea_with_little_competition_is_kept_in_one_round():
    out = agents.debate({"title": "T", "problem": "p", "customer": "c", "solution": "s"},
                        search=lambda q: [ev(1, "hackernews", "Ask HN")], check=lambda items, e: [])
    assert out["status"] == "kept" and out["rounds"] == 1 and out["evidence"]


def test_crowded_idea_is_refined_then_dropped_after_three_rounds():
    crowded = [ev(i) for i in range(6)]
    out = agents.debate({"title": "T", "problem": "p", "customer": "c", "solution": "s"},
                        search=lambda q: crowded, check=lambda items, e: [])
    assert out["status"] == "dropped" and out["rounds"] == 3 and len(out["log"]) == 3
    assert "(focused)" in out["idea"]["title"] and "defeated with evidence" in out["reason"]


def test_ungrounded_objection_is_ignored_by_critic():
    crowded = [ev(i) for i in range(6)]
    out = agents.debate({"title": "T", "problem": "p", "customer": "c", "solution": "s"},
                        search=lambda q: crowded, check=lambda items, e: [i["dimension"] for i in items])
    assert out["status"] == "kept" and out["log"][0]["dropped_by_critic"] == 1


def test_ideas_endpoint(monkeypatch):
    monkeypatch.setattr(clients, "gaps", lambda top=6: GAPS)
    monkeypatch.setattr(clients, "search", lambda q, k=6, filters=None: [ev(1, "hackernews", "Ask HN: exam stress")])
    monkeypatch.setattr(clients, "check_claims", lambda items, evidence: [])
    out = TestClient(main.app).post("/ideas", json={"profile": PROFILE, "n": 2}).json()
    assert len(out["kept"]) == 2 and out["kept"][0]["idea"]["niche"] == "education"
    assert all(k["evidence"][0]["evidence_id"].startswith("card_") for k in out["kept"])
