"""robots.txt check for non-API hosts, cached per host."""
from __future__ import annotations

import urllib.robotparser
from typing import Callable

import httpx

from .policy import USER_AGENT

_parsers: dict[str, urllib.robotparser.RobotFileParser] = {}


def allowed(url: str, host: str, fetch: Callable[[str], str] | None = None) -> bool:
    if host not in _parsers:
        rp = urllib.robotparser.RobotFileParser()
        try:
            text = fetch(f"https://{host}/robots.txt") if fetch else httpx.get(
                f"https://{host}/robots.txt", headers={"User-Agent": USER_AGENT}, timeout=10).text
            rp.parse(text.splitlines())
        except Exception:
            rp.parse(["User-agent: *", "Disallow: /"])  # cannot read robots.txt -> do not crawl
        _parsers[host] = rp
    return _parsers[host].can_fetch(USER_AGENT, url)
