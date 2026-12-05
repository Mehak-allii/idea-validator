"""HTTP calls from the orchestrator to the other modules."""
from __future__ import annotations

import os
import time
from typing import Any

import httpx

URL = {k: os.getenv(f"{k.upper()}_URL", f"http://{k}:8000")
       for k in ("kb", "critic", "validators", "verdict", "ideation", "analyst", "agentops")}


def _post(svc: str, path: str, body: dict, timeout: float = 120, retries: int = 2) -> Any:
    """POST to a module; connection drops and timeouts (e.g. a pod restarting) are retried with a short wait."""
    for attempt in range(retries + 1):
        try:
            r = httpx.post(f"{URL[svc]}{path}", json=body, timeout=timeout)
            r.raise_for_status()
            return r.json()
        except httpx.TransportError:
            if attempt == retries:
                raise
            time.sleep(3 * (attempt + 1))


def search(query: str, k: int = 8) -> list[dict]:
    return _post("kb", "/search", {"query": query, "k": k})["items"]


def input_check(text: str) -> dict:
    return _post("critic", "/input-check", {"text": text}, 15)


def claims(items: list[dict], evidence: list[dict], idea: dict | None = None) -> list[str]:
    return _post("critic", "/claims", {"items": items, "evidence": evidence, "idea": idea or {}}, 30)["unsupported"]


def challenge(body: dict) -> dict:
    return _post("critic", "/challenge", body, 60)


def score(idea: dict, profile: dict, evidence: list[dict], dimensions: list[str] | None = None) -> dict:
    return _post("validators", "/score", {"idea": idea, "profile": profile, "evidence": evidence, "dimensions": dimensions}, 240)


def verdict(req: dict) -> dict:
    return _post("verdict", "/verdict", req, 30)


def ideas(profile: dict, n: int, niche: str | None = None) -> dict:
    return _post("ideation", "/ideas", {"profile": profile, "n": n, "niche": niche}, 600)


def emit_trace(event: dict) -> None:
    """Best effort: M13 stores traces; the run never fails because tracing is down."""
    try:
        httpx.post(f"{URL['agentops']}/traces", json=event, timeout=2)
    except httpx.HTTPError:
        pass
