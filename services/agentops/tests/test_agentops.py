import pytest
from fastapi.testclient import TestClient
from src import analytics, main
from src.store import MemoryStore

DIMS = analytics.DIMENSIONS


def run_events(run_id, scores, verdict="GO", score=72.0, fallbacks=0, abstained=(), ts="2026-12-01T10:00:00", paused=False):
    ev = [{"run_id": run_id, "seq": 0, "kind": "validate", "step": "input_check", "status": "done", "ms": 40, "ts": ts,
           "detail": None, "spend": {"tokens": 0, "cost_usd": 0, "pages": 0}},
          {"run_id": run_id, "seq": 1, "kind": "validate", "step": "score", "status": "done", "ms": 3000, "ts": ts,
           "detail": {"fallbacks": fallbacks, "abstained": list(abstained), "scores": scores},
           "spend": {"tokens": 9000, "cost_usd": 0.004, "pages": 4}}]
    if paused:
        ev.append({"run_id": run_id, "seq": 2, "kind": "validate", "step": "critic", "status": "paused", "ts": ts, "detail": {}})
    ev += [{"run_id": run_id, "seq": 3, "kind": "validate", "step": "verdict", "status": "done", "ms": 30, "ts": ts,
            "detail": {"verdict": verdict, "score": score}, "spend": {"tokens": 9000, "cost_usd": 0.004, "pages": 4}},
           {"run_id": run_id, "seq": 4, "kind": "validate", "step": "run", "status": "done", "ts": ts, "detail": {}}]
    return ev


@pytest.fixture(autouse=True)
def fresh():
    main._store["s"] = MemoryStore()
    yield


def test_run_summary_and_metrics():
    events = run_events("r1", {d: 3.0 for d in DIMS}) + run_events("r2", {d: 4.0 for d in DIMS}, "PIVOT", 60, 1, ["risk"], paused=True)
    s = analytics.run_summary(run_events("r1", {d: 3.0 for d in DIMS}))
    assert s["status"] == "done" and s["verdict"] == "GO" and s["total_ms"] == 3070 and s["tokens"] == 9000
    m = analytics.metrics(events)
    assert m["runs"] == 2 and m["verdicts"] == {"GO": 1, "PIVOT": 1} and m["fallback_runs"] == 1
    assert m["paused_rate"] == 0.5 and m["abstain_rate"] == round(1 / 12, 3) and m["latency_ms"]["score_p50"] == 3000


def test_psi_is_zero_for_same_distribution_and_large_for_shift():
    assert analytics.psi([1, 2, 3, 4], [1, 2, 3, 4]) == 0
    assert analytics.psi([1, 1, 1, 2], [4, 4, 4.5, 5]) > 0.25


def test_drift_flags_shifted_dimension_only():
    base = [analytics.run_summary(run_events(f"b{i}", {d: 3.0 for d in DIMS})) for i in range(5)]
    recent = [analytics.run_summary(run_events(f"n{i}", {**{d: 3.0 for d in DIMS}, "competition": 4.8})) for i in range(5)]
    rep = analytics.drift(base, recent)
    assert rep["status"] == "DRIFT" and rep["dimensions"]["competition"]["status"] == "DRIFT"
    assert rep["dimensions"]["feasibility"]["status"] == "OK"


def test_api_trace_metrics_drift_dashboard():
    c = TestClient(main.app)
    for i in range(4):
        for e in run_events(f"run-{i}", {d: 2.0 + i * 0.8 for d in DIMS}, ts=f"2026-12-0{i + 1}T10:00:00"):
            assert c.post("/traces", json=e).status_code == 202
    t = c.get("/runs/run-0/trace").json()
    assert t["summary"]["verdict"] == "GO" and len(t["events"]) == 4
    assert "Trace run-0" in c.get("/runs/run-0/trace?view=html").text
    assert c.get("/metrics").json()["runs"] == 4
    d = c.get("/drift").json()
    assert d["baseline_runs"] == 2 and d["recent_runs"] == 2
    c.post("/eval-reports", json={"kind": "agent", "report": {"accuracy": 0.7, "passed": True, "n": 10, "labels": ["GO"],
                                                             "confusion": {"GO": {"GO": 7}}}})
    html = c.get("/dashboard").text
    assert "AgentOps dashboard" in html and "PASS" in html and "run-0"[:8] in html
    assert c.get("/runs/nope/trace").status_code == 404 and c.post("/traces", json={"x": 1}).status_code == 422


def test_replay_compares_recorded_and_new_verdict(monkeypatch):
    class R:
        def __init__(self, body):
            self.body = body

        def raise_for_status(self):
            return self

        def json(self):
            return self.body
    run = {"verdict": {"verdict": "GO", "score": 72.0}, "verdict_request": {"scores": [{}] * 6, "rubrics_version": "r1"}}
    monkeypatch.setattr(main.httpx, "get", lambda *a, **k: R(run))
    monkeypatch.setattr(main.httpx, "post", lambda *a, **k: R({"verdict": "GO", "score": 72.0, "engine_version": "m11@v1"}))
    r = TestClient(main.app).get("/runs/x/replay").json()
    assert r["identical"] is True and r["inputs"]["scores"] == 6


def test_kb_stats_from_reads_freshness_and_niches():
    from datetime import date, datetime, timezone

    from src.store import KB_SQL, kb_stats_from

    class Conn:
        def execute(self, sql):
            rows = {KB_SQL["freshness"]: [(1600, datetime(2026, 12, 4, 9, tzinfo=timezone.utc), 120, date(2026, 12, 3))],
                    KB_SQL["last_ingest"]: [(datetime(2026, 12, 4, 8, tzinfo=timezone.utc), None, 1600, 40, 90)],
                    KB_SQL["by_source"]: [("hackernews", 900), ("github", 700)],
                    KB_SQL["niches"]: [("devtools", 30, 400)]}[sql]

            class Cur(list):
                def fetchone(self):
                    return self[0]
            return Cur(rows)
    s = kb_stats_from(Conn())
    assert s["cards"] == 1600 and s["cards_last_7_days"] == 120 and s["by_source"]["github"] == 700
    assert s["niche_coverage"][0] == {"niche": "devtools", "recent_7d": 30, "older": 400}
