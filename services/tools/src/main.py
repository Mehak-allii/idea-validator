"""M5 Tool Layer: the single controlled exit to the internet.

POST /fetch applies, in order: https only -> domain allow-list -> robots.txt
(non-API hosts) -> cache -> per-domain rate limit -> request with retries and
back-off -> sanitiser. API keys are added here, never by callers.
"""
from __future__ import annotations

import os
import time
from datetime import datetime, timezone
from typing import Any, Literal, Optional
from urllib.parse import urlparse

import httpx
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from . import robots
from .cache import TTLCache
from .policy import USER_AGENT, auth_header, policy_for
from .ratelimit import RateLimiter
from .sanitize import sanitize_json, sanitize_text

SERVICE = "tools"
app = FastAPI(title="M5 Tool Layer")
CACHE = TTLCache()
LIMITER = RateLimiter()
METRICS = {"fetches": 0, "cache_hits": 0, "blocked_domain": 0, "blocked_robots": 0,
           "injections_removed": 0, "upstream_errors": 0, "retries": 0}
MAX_RETRIES = int(os.getenv("TOOLS_MAX_RETRIES", "3"))


class FetchRequest(BaseModel):
    url: str
    method: Literal["GET", "POST"] = "GET"
    json_body: Optional[Any] = None
    cache_ttl_s: float = Field(default=3600, ge=0, le=86400)
    caller: str = "unknown"


class FetchResponse(BaseModel):
    url: str
    status: int
    data: Any
    from_cache: bool
    injections_removed: int
    fetched_at: str


@app.get("/health")
def health():
    return {"status": "ok", "service": SERVICE}


@app.get("/ready")
def ready():
    return {"status": "ready", "service": SERVICE, "version": os.getenv("APP_VERSION", "dev")}


@app.get("/metrics")
def metrics():
    return METRICS


def _request(req: FetchRequest, headers: dict[str, str]) -> httpx.Response:
    last_exc: Optional[Exception] = None
    for attempt in range(MAX_RETRIES + 1):
        try:
            r = httpx.request(req.method, req.url, json=req.json_body, headers=headers, timeout=20)
            if r.status_code in (429, 500, 502, 503, 504) and attempt < MAX_RETRIES:
                METRICS["retries"] += 1
                retry_after = r.headers.get("Retry-After", "")
                time.sleep(float(retry_after) if retry_after.isdigit() else 2 ** attempt)
                continue
            return r
        except httpx.HTTPError as e:
            last_exc = e
            if attempt < MAX_RETRIES:
                METRICS["retries"] += 1
                time.sleep(2 ** attempt)
    raise HTTPException(502, f"upstream unreachable: {last_exc}")


@app.post("/fetch", response_model=FetchResponse)
def fetch(req: FetchRequest):
    parsed = urlparse(req.url)
    host = (parsed.hostname or "").lower()
    if parsed.scheme != "https":
        METRICS["blocked_domain"] += 1
        raise HTTPException(403, "only https URLs are allowed")
    policy = policy_for(host)
    if policy is None:
        METRICS["blocked_domain"] += 1
        raise HTTPException(403, f"domain not on allow-list: {host}")
    if not policy.api and not robots.allowed(req.url, host):
        METRICS["blocked_robots"] += 1
        raise HTTPException(403, f"disallowed by robots.txt: {req.url}")

    key = TTLCache.key(req.method, req.url, req.json_body)
    cached = CACHE.get(key) if req.cache_ttl_s > 0 else None
    if cached is not None:
        METRICS["cache_hits"] += 1
        return FetchResponse(**{**cached, "from_cache": True})

    LIMITER.wait(host, policy.min_interval_s)
    headers = {"User-Agent": USER_AGENT, "Accept": "application/json", **auth_header(policy)}
    METRICS["fetches"] += 1
    r = _request(req, headers)
    if r.status_code >= 400:
        METRICS["upstream_errors"] += 1
        raise HTTPException(502, f"upstream returned {r.status_code}: {r.text[:200]}")

    try:
        data, removed = sanitize_json(r.json())
    except ValueError:
        data, removed = sanitize_text(r.text)
    METRICS["injections_removed"] += removed
    result = {"url": req.url, "status": r.status_code, "data": data, "from_cache": False,
              "injections_removed": removed, "fetched_at": datetime.now(timezone.utc).isoformat()}
    if req.cache_ttl_s > 0:
        CACHE.set(key, result, req.cache_ttl_s)
    return FetchResponse(**result)
