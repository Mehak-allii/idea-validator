"""Hacker News via the official Algolia HN Search API: Show HN and Launch HN posts."""
from __future__ import annotations

import time
from typing import Callable, Iterator

from ..normalize import make_card

API = "https://hn.algolia.com/api/v1/search_by_date"


def parse_hit(hit: dict) -> dict | None:
    title = (hit.get("title") or "").strip()
    if not title:
        return None
    for prefix in ("Show HN:", "Launch HN:"):
        if title.startswith(prefix):
            title = title[len(prefix):].strip()
    name, _, summary = title.partition(" – ")
    if not summary:
        name, _, summary = title.partition(" - ")
    url = hit.get("url") or f"https://news.ycombinator.com/item?id={hit.get('objectID')}"
    return make_card(name=name or title, summary=summary or title, url=url, source="hackernews",
                     published_at=hit.get("created_at"), body=hit.get("story_text") or "")


def collect(fetch: Callable, max_items: int = 800) -> Iterator[dict]:
    """Walk back in time with created_at_i windows (Algolia caps one query at 1000 hits).
    85% of the budget goes to Show HN, the rest to Launch HN (YC companies)."""
    budgets = {"show_hn": int(max_items * 0.85), "launch_hn": max_items - int(max_items * 0.85)}
    for tag, budget in budgets.items():
        seen, upper = 0, int(time.time())
        while seen < budget:
            hits = fetch(f"{API}?tags={tag}&hitsPerPage=100&numericFilters=created_at_i<{upper}").get("hits", [])
            if not hits:
                break
            for hit in hits:
                card = parse_hit(hit)
                if card and seen < budget:
                    seen += 1
                    yield card
            upper = min(int(h.get("created_at_i", upper)) for h in hits) - 1
