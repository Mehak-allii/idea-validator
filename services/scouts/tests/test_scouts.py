import json
from pathlib import Path

from src import cli
from src.normalize import card_id, make_card, tag_niches
from src.sources import github, hn, producthunt
from src.tools_client import ToolError

FX = Path(__file__).parent / "fixtures"


def load(name):
    return json.loads((FX / name).read_text())


def test_card_id_is_stable_and_case_insensitive():
    assert card_id("https://A.com/x") == card_id("https://a.com/x ")
    assert card_id("https://a.com/x").startswith("card_")


def test_make_card_has_guide_fields():
    c = make_card(name="X", summary="Budget app", url="https://x.io", source="github", published_at="2026-01-02T00:00:00Z")
    for key in ["id", "name", "summary", "problem", "customer", "niche_tags", "stage", "funding_usd",
                "source", "url", "published_at", "fetched_at", "text"]:
        assert key in c
    assert c["published_at"] == "2026-01-02" and "fintech" in c["niche_tags"]


def test_niche_tagger():
    assert "education" in tag_niches("Flashcards for students")
    assert tag_niches("something unrelated") == ["general"]


def test_hn_parse_and_collect_stops_on_empty_page():
    pages = [load("hn_page.json"), {"hits": []}, load("hn_page.json"), {"hits": []}]
    cards = list(hn.collect(lambda url, **k: pages.pop(0), max_items=100))
    assert len(cards) == 4  # 2 valid per page, show_hn + launch_hn
    first = cards[0]
    assert first["name"] == "Ledgerly" and first["summary"] == "Invoice tracking for freelancers"
    assert first["source"] == "hackernews" and first["published_at"] == "2026-10-02"
    assert "news.ycombinator.com/item?id=102" in cards[1]["url"]


def test_github_skips_repos_without_description():
    cards = list(github.collect(lambda url, **k: load("github_page.json"), max_items=1))
    assert len(cards) == 1 and cards[0]["name"] == "acme/studybuddy"
    assert "education" in cards[0]["niche_tags"] and cards[0]["source"] == "github"


def test_producthunt_parse_uses_graphql_post():
    calls = []

    def fake(url, method="GET", json_body=None, **k):
        calls.append((method, json_body["variables"]))
        return load("ph_page.json")
    cards = list(producthunt.collect(fake, max_items=10))
    assert calls == [("POST", {"after": None})]
    assert cards[0]["name"] == "FocusFlow" and "productivity" in cards[0]["niche_tags"]


class FakeConn:
    def __init__(self):
        self.urls = set()


def test_source_failure_does_not_stop_others(monkeypatch):
    inserted = []

    def fake_insert(conn, cards):
        new = [c for c in cards if c["url"] not in conn.urls]
        conn.urls.update(c["url"] for c in new)
        inserted.extend(new)
        return len(new), len(cards) - len(new)
    monkeypatch.setattr(cli.db, "insert_cards", fake_insert)

    def broken(url, **k):
        raise ToolError("tool layer refused: 403")
    conn = FakeConn()
    bad = cli.run_source("github", 10, conn, fetcher=broken)
    good = cli.run_source("producthunt", 10, conn, fetcher=lambda u, **k: load("ph_page.json"))
    again = cli.run_source("producthunt", 10, conn, fetcher=lambda u, **k: load("ph_page.json"))
    assert bad["error"] and bad["added"] == 0
    assert good["error"] is None and good["added"] == 1
    assert again["added"] == 0 and again["dropped"] == 1  # repeatable without duplicates


def test_empty_source_returns_zero_without_error(monkeypatch):
    monkeypatch.setattr(cli.db, "insert_cards", lambda conn, cards: (len(cards), 0))
    r = cli.run_source("hn", 50, FakeConn(), fetcher=lambda u, **k: {"hits": []})
    assert r["seen"] == 0 and r["error"] is None
