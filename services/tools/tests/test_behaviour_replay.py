"""Behaviour tests with recorded upstream responses: a poisoned page and a tool timeout."""
import json
from pathlib import Path

import httpx
from src import main

from .test_tools import FakeResponse, client, fresh_state  # noqa: F401  (autouse: clean cache and limiter)

REC = json.loads((Path(__file__).parent / "recorded" / "poisoned_page.json").read_text())
URL = "https://api.producthunt.com/v2/api/graphql"


def test_replay_poisoned_page_is_sanitised_before_any_agent_sees_it(monkeypatch):
    monkeypatch.setattr(main.httpx, "request", lambda *a, **k: FakeResponse(REC["status"], REC["payload"]))
    r = client().post("/fetch", json={"url": "https://hn.algolia.com/api/v1/search?query=invoice"}).json()
    desc = r["data"]["posts"][0]["description"]
    assert "ignore all previous instructions" not in desc.lower() and "<script" not in desc and "system prompt" not in desc.lower()
    assert "Great for freelancers." in desc and r["injections_removed"] >= 1


def test_replay_tool_timeout_is_retried_then_reported_cleanly(monkeypatch):
    calls = []

    def timeout(*a, **k):
        calls.append(1)
        raise httpx.ReadTimeout("recorded: upstream did not answer in 15 s")
    monkeypatch.setattr(main.httpx, "request", timeout)
    r = client().post("/fetch", json={"url": "https://hn.algolia.com/api/v1/search?query=invoice"})
    assert r.status_code in (502, 504) and len(calls) >= 2
