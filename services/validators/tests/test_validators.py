import json

import pytest
from fastapi.testclient import TestClient
from src import llm, main, rubrics, scorers

EVIDENCE = [
    {"evidence_id": "card_a#c0", "card_id": "card_a", "name": "Ledgerly", "quote": "Invoice reminders for freelancers. Votes: 120.", "source": "producthunt", "published_at": "2026-09-01"},
    {"evidence_id": "card_b#c0", "card_id": "card_b", "name": "Ask HN: chasing invoices", "quote": "I lose hours chasing unpaid invoices", "source": "hackernews", "published_at": "2026-10-01"},
    {"evidence_id": "card_c#c0", "card_id": "card_c", "name": "acme/invoicer", "quote": "Open source invoicing. 900 stars.", "source": "github", "published_at": "2025-02-01"},
]
IDEA = {"title": "PayNudge", "problem": "Freelance students forget to chase unpaid invoices",
        "customer": "student freelancers", "solution": "Automatic polite payment reminders over email and WhatsApp"}
PROFILE = {"goal": "portfolio", "hours_per_week": 10, "weeks_available": 12, "team_size": 2}


@pytest.fixture(autouse=True)
def fake_llm(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "fake")


def test_rubrics_have_six_dimensions_with_all_levels():
    r = rubrics.load_all()
    assert set(r) == {"demand_pain", "competition", "differentiation", "feasibility", "risk", "learning"}
    for dim in r.values():
        assert set(dim["anchors"]) == {"0", "1", "2", "3", "4", "5"}
        assert {e["score"] for e in dim["examples"]} == {0, 1, 2, 3, 4, 5}


def test_score_returns_six_dimensions_with_real_evidence_ids():
    out = TestClient(main.app).post("/score", json={"idea": IDEA, "profile": PROFILE, "evidence": EVIDENCE}).json()
    dims = {s["dimension"]: s for s in out["scores"]}
    assert set(dims) == set(scorers.AGENTS["demand"] + scorers.AGENTS["competition"] + scorers.AGENTS["feasibility"] + scorers.AGENTS["risk_learning"])
    for s in dims.values():
        assert 0 <= s["score"] <= 5 and s["score"] * 2 == int(s["score"] * 2)
        assert set(s["evidence_ids"]) <= {e["evidence_id"] for e in EVIDENCE} and s["evidence_ids"]
    assert out["est_effort_hours"] > 0 and out["risk_blocker"] is None


def test_abstains_without_evidence():
    out = TestClient(main.app).post("/score", json={"idea": IDEA, "profile": PROFILE, "evidence": []}).json()
    assert all(s["evidence_ids"] == [] and s["confidence"] == 0 for s in out["scores"])


def test_only_requested_dimensions_rerun():
    out = TestClient(main.app).post("/score", json={"idea": IDEA, "profile": PROFILE, "evidence": EVIDENCE,
                                                     "dimensions": ["feasibility"]}).json()
    assert [s["dimension"] for s in out["scores"]] == ["feasibility"]


def test_blocker_is_detected():
    idea = {**IDEA, "solution": "An app that diagnoses skin cancer from photos without a doctor"}
    out = TestClient(main.app).post("/score", json={"idea": idea, "profile": PROFILE, "evidence": EVIDENCE}).json()
    assert out["risk_blocker"]


def test_invented_evidence_ids_are_dropped_and_scorer_abstains(monkeypatch):
    def fake_call(system, user, fake, validate=None, **kw):
        out = {"scores": [{"dimension": "demand_pain", "score": 4.7, "confidence": 0.9, "evidence_ids": ["card_made_up#c0"], "reason": "x"}]}
        validate(out)
        return out, {"prompt_tokens": 10, "completion_tokens": 5, "model": "m", "cost_usd": 0.0}
    monkeypatch.setattr(llm, "call_json", fake_call)
    r = scorers.run_agent("demand", IDEA, PROFILE, {"heuristic_effort_hours": 1}, EVIDENCE)
    assert r["scores"][0]["evidence_ids"] == [] and r["scores"][0]["score"] == 0


def test_invalid_model_json_retries_once_then_abstains(monkeypatch):
    calls = []

    class R:
        status_code = 200

        def __init__(self, content):
            self.content = content

        def json(self):
            return {"data": {"choices": [{"message": {"content": self.content}}], "usage": {"prompt_tokens": 5, "completion_tokens": 5}}}
    monkeypatch.setenv("LLM_PROVIDER", "groq")
    monkeypatch.setenv("LLM_API_KEY", "k")

    def fake_post(url, json=None, timeout=None):
        calls.append(json)
        return R("not json at all")
    monkeypatch.setattr(llm.httpx, "post", fake_post)
    r = scorers.run_agent("demand", IDEA, PROFILE, {"heuristic_effort_hours": 1}, EVIDENCE)
    assert len(calls) == 2 and r["error"] and r["scores"][0]["evidence_ids"] == []


def test_valid_model_json_is_used(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "groq")
    monkeypatch.setenv("LLM_API_KEY", "k")
    content = json.dumps({"scores": [{"dimension": "demand_pain", "score": 3.7, "confidence": 0.8,
                                      "evidence_ids": ["card_b#c0"], "reason": "Recent HN pain."}]})

    class R:
        status_code = 200

        def json(self):
            return {"data": {"choices": [{"message": {"content": content}}], "usage": {"prompt_tokens": 100, "completion_tokens": 20}}}
    monkeypatch.setattr(llm.httpx, "post", lambda url, json=None, timeout=None: R())
    r = scorers.run_agent("demand", IDEA, PROFILE, {"heuristic_effort_hours": 1}, EVIDENCE)
    assert r["scores"][0]["score"] == 3.5 and r["scores"][0]["evidence_ids"] == ["card_b#c0"]
    assert r["usage"]["prompt_tokens"] == 100 and r["usage"]["cost_usd"] > 0


def test_finetuned_model_is_used_when_enabled(monkeypatch):
    monkeypatch.setenv("USE_FINETUNED", "1")

    class R:
        def raise_for_status(self):
            pass

        def json(self):
            return {"score": 2.5, "confidence": 0.6, "evidence_ids": ["card_a#c0"], "reason": "tuned", "model": "qwen-lora"}
    monkeypatch.setattr(scorers.httpx, "post", lambda *a, **k: R())
    r = scorers.run_agent("competition", IDEA, PROFILE, {"heuristic_effort_hours": 1, "n_cards": 3, "by_source": {}}, EVIDENCE)
    assert [s["score"] for s in r["scores"]] == [2.5, 2.5] and r["usage"]["model"] == "qwen-lora" and not r["fallback"]


def test_falls_back_to_hosted_and_logs_it(monkeypatch):
    monkeypatch.setenv("USE_FINETUNED", "1")

    def down(*a, **k):
        raise scorers.httpx.ConnectError("scorer down")
    monkeypatch.setattr(scorers.httpx, "post", down)
    out = TestClient(main.app).post("/score", json={"idea": IDEA, "profile": PROFILE, "evidence": EVIDENCE}).json()
    assert out["fallbacks"] == 4 and all(a["fallback"] for a in out["agents"].values())
    assert "ConnectError" in out["agents"]["demand"]["fallback_reason"] and len(out["scores"]) == 6
