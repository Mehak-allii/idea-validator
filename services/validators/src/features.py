"""Computed features from evidence and profile (the non-model half of each score)."""
from __future__ import annotations

import re
from collections import Counter
from datetime import date, timedelta

STARS_RE = re.compile(r"(\d+) stars")
VOTES_RE = re.compile(r"Votes: (\d+)")
HARD_TECH = ["machine learning", " ml ", " ai ", "model", "llm", "marketplace", "payment", "real-time", "realtime",
             "mobile app", "blockchain", "hardware", "video", "computer vision", "recommendation", "scale"]
BLOCKERS = {"diagnos": "gives medical diagnoses", "legal advice": "gives legal advice",
            "scrape linkedin": "scrapes LinkedIn against its terms", "bypass paywall": "bypasses paywalls",
            "gambling": "gambling", "weapon": "weapons", "trading signal": "unlicensed financial signals"}
SENSITIVE = ["health", "children", "kids", "payment", "location", "biometric", "medical", "salary"]


def idea_text(idea: dict) -> str:
    return " ".join(str(idea.get(k, "")) for k in ("title", "problem", "customer", "solution")).strip()


def compute(idea: dict, profile: dict, evidence: list[dict]) -> dict:
    text = f" {idea_text(idea).lower()} "
    cards = {e["card_id"]: e for e in evidence}
    sources = Counter(e["source"] for e in cards.values())
    cutoff = (date.today() - timedelta(days=365)).isoformat()
    recent = sum(1 for e in cards.values() if (e.get("published_at") or "") >= cutoff)
    stars = sum(int(m) for e in cards.values() for m in STARS_RE.findall(e.get("quote", "")))
    votes = sum(int(m) for e in cards.values() for m in VOTES_RE.findall(e.get("quote", "")))
    complexity = sum(1 for k in HARD_TECH if k in text)
    available = float(profile.get("hours_per_week", 10)) * float(profile.get("weeks_available", 12)) * int(profile.get("team_size", 1))
    est = 60 + 45 * complexity + (25 if int(profile.get("team_size", 1)) == 1 else 0)
    blocker = next((v for k, v in BLOCKERS.items() if k in text), None)
    return {
        "n_cards": len(cards), "n_platforms": len(sources), "by_source": dict(sources),
        "recent_share": round(recent / len(cards), 2) if cards else 0.0,
        "github_stars_sum": stars, "producthunt_votes_sum": votes,
        "complexity": complexity, "available_hours": available, "heuristic_effort_hours": est,
        "sensitive_data": [k for k in SENSITIVE if k in text], "heuristic_blocker": blocker,
        "idea_words": len(text.split()),
    }
