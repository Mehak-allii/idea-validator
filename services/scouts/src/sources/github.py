"""GitHub via the official REST search API: repositories by topic."""
from __future__ import annotations

from typing import Callable, Iterator

from ..normalize import make_card

API = "https://api.github.com/search/repositories"
TOPICS = ["saas", "productivity", "developer-tools", "education", "fintech", "health", "ecommerce",
          "self-hosted", "open-source-alternative", "chatbot", "analytics", "note-taking", "personal-finance",
          "e-learning", "automation", "dashboard", "llm-app", "marketing", "hiring", "privacy"]


def parse_repo(item: dict) -> dict | None:
    desc = (item.get("description") or "").strip()
    if not desc:
        return None
    stars = item.get("stargazers_count", 0)
    body = f"{stars} stars. Language: {item.get('language') or 'n/a'}. Topics: {', '.join(item.get('topics') or [])}."
    return make_card(name=item.get("full_name") or item.get("name", ""), summary=desc,
                     url=item["html_url"], source="github", published_at=item.get("created_at"),
                     body=body, extra_tags=item.get("topics") or [], stage="launched")


def collect(fetch: Callable, max_items: int = 800, pages_per_topic: int = 2) -> Iterator[dict]:
    seen = 0
    for topic in TOPICS:
        for page in range(1, pages_per_topic + 1):
            if seen >= max_items:
                return
            q = f"{API}?q=topic:{topic}+stars:>30&sort=stars&order=desc&per_page=50&page={page}"
            items = fetch(q).get("items", [])
            for item in items:
                card = parse_repo(item)
                if card:
                    seen += 1
                    yield card
            if len(items) < 50:
                break
