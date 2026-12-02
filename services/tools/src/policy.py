"""Domain allow-list for the only route to the internet (M5).

api=True marks official APIs: they are used under their API terms, so robots.txt
(written for crawlers of HTML pages) is not consulted for them. Every other
allowed host is checked against robots.txt before fetching.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class DomainPolicy:
    api: bool
    min_interval_s: float
    auth_env: Optional[str] = None
    auth_format: str = "Bearer {}"


DOMAINS: dict[str, DomainPolicy] = {
    "hn.algolia.com": DomainPolicy(api=True, min_interval_s=0.3),
    "hacker-news.firebaseio.com": DomainPolicy(api=True, min_interval_s=0.1),
    "api.github.com": DomainPolicy(api=True, min_interval_s=2.2, auth_env="GITHUB_API_TOKEN"),
    "api.producthunt.com": DomainPolicy(api=True, min_interval_s=2.0, auth_env="PRODUCTHUNT_TOKEN"),
    "news.ycombinator.com": DomainPolicy(api=False, min_interval_s=2.0),
    "api.groq.com": DomainPolicy(api=True, min_interval_s=0.3, auth_env="LLM_API_KEY"),
}

USER_AGENT = "idea-validator-course-project/1.0 (CS4032 student project; contact via GitHub)"


def policy_for(host: str) -> Optional[DomainPolicy]:
    return DOMAINS.get(host.lower())


def auth_header(policy: DomainPolicy) -> dict[str, str]:
    """Keys live only in M5. Scouts never see them."""
    if not policy.auth_env:
        return {}
    token = os.getenv(policy.auth_env, "").strip()
    return {"Authorization": policy.auth_format.format(token)} if token else {}
