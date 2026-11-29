"""Scouts reach the internet only through M5 (POST /fetch)."""
from __future__ import annotations

import os
from typing import Any, Optional

import httpx

TOOLS_URL = os.getenv("TOOLS_URL", "http://tools:8000")


class ToolError(RuntimeError):
    pass


def fetch(url: str, method: str = "GET", json_body: Optional[Any] = None, caller: str = "scout",
          cache_ttl_s: float = 3600) -> Any:
    try:
        r = httpx.post(f"{TOOLS_URL}/fetch", timeout=120, json={
            "url": url, "method": method, "json_body": json_body, "caller": caller, "cache_ttl_s": cache_ttl_s})
    except httpx.HTTPError as e:
        raise ToolError(f"tool layer unreachable: {e}") from e
    if r.status_code != 200:
        raise ToolError(f"tool layer refused {url}: {r.status_code} {r.text[:200]}")
    return r.json()["data"]
