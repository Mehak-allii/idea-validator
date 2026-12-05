import pytest
from src import engine
from src.engine import Orchestrator
from src.store import MemoryStore

EV = [{"evidence_id": f"card_{i}#c0", "card_id": f"card_{i}", "name": f"P{i}", "quote": "invoice reminders for freelancers",
       "source": s, "published_at": "2026-09-01"} for i, s in enumerate(["github", "hackernews", "producthunt", "github"])]
IDEA = {"title": "PayNudge", "problem": "Student freelancers forget to chase unpaid invoices every month",
        "customer": "student freelancers in Pakistan", "solution": "Automatic polite payment reminders over WhatsApp"}
PROFILE = {"goal": "portfolio", "hours_per_week": 10, "weeks_available": 12, "team_size": 2}


class FakeClients:
    def __init__(self, tokens=1000):
        self.calls = []
        self.tokens = tokens
        self.traces = []

    def emit_trace(self, e):
        self.traces.append(e)

    def input_check(self, text):
        bad = "ransomware" in text
        return {"ok": not bad, "reasons": ["harm"] if bad else [], "injection_detected": False}

    def search(self, q, k=8):
        self.calls.append(("search", q))
        return EV

    def score(self, idea, profile, evidence, dimensions=None):
        self.calls.append(("score", tuple(dimensions or [])))
        dims = dimensions or ["demand_pain", "competition", "differentiation", "feasibility", "risk", "learning"]
        return {"scores": [{"dimension": d, "score": 3.5, "confidence": 0.8, "evidence_ids": ["card_0#c0"], "reason": "freelancers invoices"}
                           for d in dims], "est_effort_hours": 120, "risk_blocker": None, "duplicate_product": None,
                "usage": {"prompt_tokens": self.tokens, "completion_tokens": 100, "cost_usd": 0.001}, "model": "fake", "rubrics_version": "r1"}

    def claims(self, items, evidence, idea=None):
        return []

    def verdict(self, req):
        self.calls.append(("verdict", req["version"]))
        avg = sum(s["score"] for s in req["scores"]) / 6 * 20
        return {"verdict": "GO" if avg >= 70 else "PIVOT", "score": avg, "stability": "STABLE", "scores": req["scores"]}

    def challenge(self, body):
        return {"accepted": "already" in body["objection"], "reason": "grounded" if "already" in body["objection"] else "vague"}

    def ideas(self, profile, n, niche=None):
        return {"kept": [{"idea": IDEA, "rounds": 1}], "dropped": [], "usage": {"prompt_tokens": 50, "completion_tokens": 10, "cost_usd": 0}}


@pytest.fixture
def o():
    return Orchestrator(MemoryStore(), c=FakeClients())


def test_full_validate_run_reaches_verdict_with_trace(o):
    r = o.validate("u1", IDEA, PROFILE)
    run = o.store.get(r["run_id"])
    assert run["status"] == "done" and run["verdict"]["verdict"] == "GO"
    steps = [(e["step"], e["status"]) for e in run["trace"]]
    for s in engine.VALIDATE_STEPS:
        assert (s, "started") in steps and (s, "done") in steps
    assert run["gate_stats"] == {"n_sources": 4, "n_platforms": 3}
    assert run["budget"]["spent"]["tokens"] == 1100 and run["budget"]["spent"]["pages"] == 4
    assert o.c.traces and all("spend" in t for t in o.c.traces)


def test_only_relevant_evidence_counts_for_the_gate(o):
    weird = {"title": "PenguinWeave", "problem": "Penguins cannot learn underwater basket weaving anywhere nearby",
             "customer": "zoo penguins", "solution": "Underwater basket weaving lessons for penguins"}
    run = o.store.get(o.validate("u1", weird, PROFILE)["run_id"])
    assert run["gate_stats"] == {"n_sources": 0, "n_platforms": 0}
    assert engine.relevant(EV, IDEA) == EV


def test_harmful_input_is_rejected_before_any_search(o):
    run = o.store.get(o.validate("u1", {**IDEA, "solution": "ransomware for schools"}, PROFILE)["run_id"])
    assert run["status"] == "rejected" and not any(c[0] == "search" for c in o.c.calls)


def test_vague_idea_gets_at_most_three_questions_then_continues(o):
    r = o.validate("u1", {"title": "Some app", "problem": "", "customer": "", "solution": ""}, PROFILE)
    run = o.store.get(r["run_id"])
    assert run["status"] == "needs_clarification" and 1 <= len(run["questions"]) <= 3
    o.answer(r["run_id"], {"customer": "first-year students", "problem": "they cannot find study partners for exams",
                            "solution": "match students by course and free time"})
    run = o.store.get(r["run_id"])
    assert run["status"] == "done" and "first-year students" in run["idea"]["customer"]


def test_budget_pause_and_approve(monkeypatch, o):
    monkeypatch.setattr(engine, "EST_SCORE_TOKENS", 10**9)
    r = o.validate("u1", IDEA, PROFILE)
    run = o.store.get(r["run_id"])
    assert run["status"] == "awaiting_approval" and run["approval"]["step"] == "score"
    monkeypatch.setattr(engine, "EST_SCORE_TOKENS", 1000)
    o.approve(r["run_id"])
    assert o.store.get(r["run_id"])["status"] == "done"


def test_whatif_profile_change_reruns_only_feasibility(o):
    parent = o.validate("u1", IDEA, PROFILE)
    o.c.calls.clear()
    child = o.whatif(parent["run_id"], profile={"hours_per_week": 20})
    run = o.store.get(child["run_id"])
    assert run["version"] == 2 and run["parent_run_id"] == parent["run_id"] and run["status"] == "done"
    assert ("score", ("feasibility",)) in o.c.calls and not any(c[0] == "search" for c in o.c.calls)


def test_whatif_goal_only_reruns_learning(o):
    parent = o.validate("u1", IDEA, PROFILE)
    o.c.calls.clear()
    o.whatif(parent["run_id"], profile={"goal": "startup"})
    assert ("score", ("learning",)) in o.c.calls


def test_whatif_idea_change_reruns_everything(o):
    parent = o.validate("u1", IDEA, PROFILE)
    o.c.calls.clear()
    o.whatif(parent["run_id"], idea={"customer": "small shops"})
    assert any(c[0] == "search" for c in o.c.calls) and ("score", ()) in o.c.calls


def test_challenge_lowers_score_and_confidence_max_twice(o):
    run_id = o.validate("u1", IDEA, PROFILE)["run_id"]
    first = o.challenge(run_id, "competition", "Ledgerly already does this")
    assert first["applied"]
    c1 = o.store.get(first["run_id"])
    comp = next(s for s in c1["scores"] if s["dimension"] == "competition")
    assert comp["score"] == 3.0 and comp["confidence"] == 0.7 and c1["version"] == 2
    second = o.challenge(first["run_id"], "competition", "X already does this too")
    third = o.challenge(second["run_id"], "competition", "Y already does this as well")
    assert second["applied"] and not third["applied"] and "limit" in third["reason"]
    assert not o.challenge(run_id, "risk", "meh")["accepted"]


def test_module_failure_marks_run_failed(o):
    def boom(*a, **k):
        raise ConnectionError("kb down")
    o.c.search = boom
    run = o.store.get(o.validate("u1", IDEA, PROFILE)["run_id"])
    assert run["status"] == "failed" and "retrieve" in run["error"]


def test_discover_run(o):
    run = o.store.get(o.discover("u1", PROFILE, n=2)["run_id"])
    assert run["status"] == "done" and run["discover"]["kept"][0]["idea"]["title"] == "PayNudge"


def test_trace_records_dimension_scores_and_verdict_inputs_for_replay(o):
    run = o.store.get(o.validate("u1", IDEA, PROFILE)["run_id"])
    score_done = next(e for e in run["trace"] if e["step"] == "score" and e["status"] == "done")
    assert score_done["detail"]["scores"]["feasibility"] == 3.5
    assert run["verdict_request"]["scores"] and run["verdict_request"]["run_id"] == run["run_id"]


def test_client_retries_when_a_module_drops_the_connection(monkeypatch):
    from src import clients
    calls = []

    class R:
        def raise_for_status(self):
            pass

        def json(self):
            return {"items": [1]}

    def flaky(*a, **k):
        calls.append(1)
        if len(calls) < 3:
            raise clients.httpx.RemoteProtocolError("Server disconnected")
        return R()
    monkeypatch.setattr(clients.httpx, "post", flaky)
    monkeypatch.setattr(clients.time, "sleep", lambda s: None)
    assert clients.search("q") == [1] and len(calls) == 3


def test_pg_store_retries_connection_while_database_restarts(monkeypatch):
    from src import store as st

    class DbDown(Exception):
        pass

    class FakePsycopg:
        OperationalError = DbDown
        calls = 0

        @classmethod
        def connect(cls, dsn, connect_timeout=5):
            cls.calls += 1
            if cls.calls < 3:
                raise DbDown("connection refused")
            return "conn"
    s = st.PgStore.__new__(st.PgStore)
    s.psycopg, s.dsn = FakePsycopg, "x"
    monkeypatch.setattr(st.time, "sleep", lambda x: None)
    assert s.connect() == "conn" and FakePsycopg.calls == 3
