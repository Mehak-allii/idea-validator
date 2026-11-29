"""Product Hunt via the official GraphQL API v2 (token added by M5)."""
from __future__ import annotations

from typing import Callable, Iterator

from ..normalize import make_card

API = "https://api.producthunt.com/v2/api/graphql"
QUERY = """query($after: String) {
  posts(first: 20, order: VOTES, after: $after) {
    pageInfo { endCursor hasNextPage }
    edges { node { id name tagline description url website votesCount createdAt
      topics(first: 5) { edges { node { name } } } } }
  }
}"""


def parse_post(node: dict) -> dict | None:
    if not node.get("name") or not (node.get("url") or node.get("website")):
        return None
    topics = [e["node"]["name"] for e in (node.get("topics") or {}).get("edges", [])]
    body = f"{node.get('description') or ''} Votes: {node.get('votesCount', 0)}. Topics: {', '.join(topics)}."
    return make_card(name=node["name"], summary=node.get("tagline") or "", url=node.get("url") or node.get("website") or "",
                     source="producthunt", published_at=node.get("createdAt"), body=body,
                     extra_tags=topics, stage="launched")


def collect(fetch: Callable, max_items: int = 400) -> Iterator[dict]:
    seen, after = 0, None
    while seen < max_items:
        data = fetch(API, method="POST", json_body={"query": QUERY, "variables": {"after": after}})
        posts = (data.get("data") or {}).get("posts") or {}
        for edge in posts.get("edges", []):
            card = parse_post(edge.get("node") or {})
            if card:
                seen += 1
                yield card
        info = posts.get("pageInfo") or {}
        if not info.get("hasNextPage"):
            break
        after = info.get("endCursor")
