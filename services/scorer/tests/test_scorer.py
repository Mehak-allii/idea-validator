import json

import httpx
import pytest
from fastapi.testclient import TestClient
from src import main

EV = [{"evidence_id": "card_a#c0", "card_id": "card_a", "name": "Ledgerly", "quote": "invoice reminders", "source": "github"}]
BODY = {"idea": {"title": "PayNudge", "problem": "unpaid invoices"}, "profile": {"goal": "portfolio"}, "evidence": EV,
        "dimension": "competition"}


class Resp:
    def __init__(self, content, status=200):
        self.content, self.status_code = content, status

    def raise_for_status(self):
        if self.status_code >= 400:
            raise httpx.HTTPStatusError("x", request=None, response=None)

    def json(self):
        return {"choices": [{"message": {"content": self.content}}]}


@pytest.fixture(autouse=True)
def reset():
    for k in main.METRICS:
        main.METRICS[k] = 0


def test_valid_answer_is_cleaned(monkeypatch):
    monkeypatch.setattr(main.httpx, "post", lambda *a, **k: Resp(json.dumps(
        {"score": 3.2, "confidence": 0.8, "evidence_ids": ["card_a#c0", "made_up#c1"], "reason": "two competitors"})))
    r = TestClient(main.app).post("/score", json=BODY).json()
    assert r["score"] == 3.0 and r["evidence_ids"] == ["card_a#c0"] and r["model"] == main.MODEL_NAME


def test_invalid_json_retries_once_then_502(monkeypatch):
    calls = []
    monkeypatch.setattr(main.httpx, "post", lambda *a, **k: calls.append(1) or Resp("not json"))
    r = TestClient(main.app).post("/score", json=BODY)
    assert r.status_code == 502 and len(calls) == 2 and main.METRICS["retries"] == 1


def test_model_down_gives_503(monkeypatch):
    def down(*a, **k):
        raise httpx.ConnectError("down")
    monkeypatch.setattr(main.httpx, "post", down)
    assert TestClient(main.app).post("/score", json=BODY).status_code == 503


def test_unknown_dimension_422():
    assert TestClient(main.app).post("/score", json={**BODY, "dimension": "vibes"}).status_code == 422


def test_ready_reports_model_state(monkeypatch):
    def down(*a, **k):
        raise httpx.ConnectError("down")
    monkeypatch.setattr(main.httpx, "get", down)
    r = TestClient(main.app).get("/ready").json()
    assert r["status"] == "ready" and r["model_loaded"] is False
