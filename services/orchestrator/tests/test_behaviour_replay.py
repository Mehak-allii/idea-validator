"""Behaviour tests at pipeline level with recorded module answers: an empty source and a timing-out tool."""
import httpx
from src.engine import Orchestrator
from src.store import MemoryStore

from .test_orchestrator import IDEA, PROFILE, FakeClients


class EmptySource(FakeClients):
    def search(self, q, k=8):
        self.calls.append(("search", q))
        return []   # recorded: knowledge base had nothing for this niche

    def score(self, idea, profile, evidence, dimensions=None):
        assert evidence == []
        dims = dimensions or ["demand_pain", "competition", "differentiation", "feasibility", "risk", "learning"]
        return {"scores": [{"dimension": d, "score": 0, "confidence": 0, "evidence_ids": [], "reason": "abstained: no supporting evidence"}
                           for d in dims], "usage": {"prompt_tokens": 0, "completion_tokens": 0, "cost_usd": 0}, "rubrics_version": "r1"}


class TimeoutTool(FakeClients):
    def search(self, q, k=8):
        raise httpx.ReadTimeout("recorded: kb did not answer")


def make(c):
    return Orchestrator(MemoryStore(), c=c)


def test_replay_empty_source_gives_zero_sources_to_the_verdict_gate():
    c = EmptySource()
    o = make(c)
    run = o.store.get(o.validate("u1", IDEA, PROFILE, answers={})["run_id"])
    assert run["status"] == "done" and run["verdict_request"]["gates"]["n_sources"] == 0
    assert all(not s["evidence_ids"] for s in run["scores"])


def test_replay_tool_timeout_fails_the_run_cleanly_with_the_step_named():
    o = make(TimeoutTool())
    run = o.store.get(o.validate("u1", IDEA, PROFILE, answers={})["run_id"])
    assert run["status"] == "failed" and run["error"].startswith("retrieve: ReadTimeout")
    assert any(e["step"] == "retrieve" and e["status"] == "failed" for e in run["trace"])
