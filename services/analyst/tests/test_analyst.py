from datetime import date

from fastapi.testclient import TestClient
from src.main import app
from src.trends import build_niches, gaps, label, last_months


def test_last_months_is_ordered_and_crosses_year():
    m = last_months(3, today=date(2026, 2, 15))
    assert m == ["2025-12", "2026-01", "2026-02"]


def test_trend_labels():
    assert label([0] * 6 + [1, 1, 1, 3, 4, 5], total=20, saturated_at=100) == "rising"
    assert label([10] * 12, total=500, saturated_at=100) == "saturated"
    assert label([2] * 12, total=24, saturated_at=100) == "flat"


def test_build_niches_and_gaps_rank_demand_over_supply():
    months = last_months(12, today=date(2026, 11, 1))
    rows = [("education", months[-1], 6), ("education", months[-2], 5), ("devtools", months[-1], 2)]
    by_source = {"education": {"hackernews": 30, "github": 3}, "devtools": {"hackernews": 5, "github": 60, "producthunt": 20},
                 "general": {"hackernews": 99}}
    niches = build_niches(rows, months, by_source)
    assert {n["niche"] for n in niches} == {"education", "devtools", "general"}
    edu = next(n for n in niches if n["niche"] == "education")
    assert edu["trend"] == "rising" and edu["monthly"][months[-1]] == 6
    g = gaps(niches)
    assert g[0]["niche"] == "education" and all(x["niche"] != "general" for x in g)


def test_health():
    assert TestClient(app).get("/health").json()["status"] == "ok"
