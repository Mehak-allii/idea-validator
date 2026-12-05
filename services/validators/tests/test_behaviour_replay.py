"""Behaviour test with a recorded model response (no model, no network, no cost)."""
import json
from pathlib import Path

from src import llm, scorers

from .test_validators import EVIDENCE, IDEA, PROFILE

REC = json.loads((Path(__file__).parent / "recorded" / "groq_invalid_then_valid.json").read_text())


class Replay:
    def __init__(self, body):
        self.status_code, self.body, self.text = 200, body, json.dumps(body)

    def json(self):
        return self.body


def test_replay_invalid_json_from_scorer_is_retried_and_valid_answer_used(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "groq")
    monkeypatch.setenv("LLM_API_KEY", "k")
    queue = [Replay(r) for r in REC["responses"]]
    monkeypatch.setattr(llm.httpx, "post", lambda *a, **k: queue.pop(0))
    r = scorers.run_agent("demand", IDEA, PROFILE, {"heuristic_effort_hours": 1}, EVIDENCE)
    s = r["scores"][0]
    assert not queue and r["error"] is None
    assert s["score"] == 3.5 and s["evidence_ids"] == ["card_b#c0"]
