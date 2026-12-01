"""Calls to other modules (M6 KB, M7 analyst, M12 critic)."""
from __future__ import annotations

import os

import httpx

KB = os.getenv("KB_URL", "http://kb:8000")
ANALYST = os.getenv("ANALYST_URL", "http://analyst:8000")
CRITIC = os.getenv("CRITIC_URL", "http://critic:8000")


def search(query: str, k: int = 6, filters: dict | None = None) -> list[dict]:
    r = httpx.post(f"{KB}/search", json={"query": query, "k": k, "filters": filters or {}}, timeout=90)
    r.raise_for_status()
    return r.json()["items"]


def gaps(top: int = 6) -> list[dict]:
    r = httpx.get(f"{ANALYST}/gaps", params={"top": top}, timeout=30)
    r.raise_for_status()
    return r.json()["gaps"]


def check_claims(items: list[dict], evidence: list[dict]) -> list[str]:
    """Returns the dimensions/keys whose claims are NOT supported by the evidence."""
    r = httpx.post(f"{CRITIC}/claims", json={"items": items, "evidence": evidence}, timeout=30)
    r.raise_for_status()
    return r.json()["unsupported"]
