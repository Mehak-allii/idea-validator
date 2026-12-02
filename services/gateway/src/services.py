"""M2 services: password hashing, login tokens, rate limits and the verdict cache (Redis)."""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import time
from typing import Optional

TOKEN_TTL = 7 * 24 * 3600
CACHE_TTL = 7 * 24 * 3600


class MemoryKV:
    def __init__(self) -> None:
        self.d: dict[str, tuple[float, str]] = {}

    def get(self, k: str) -> Optional[str]:
        v = self.d.get(k)
        if not v or v[0] < time.time():
            return None
        return v[1]

    def set(self, k: str, v: str, ex: int) -> None:
        self.d[k] = (time.time() + ex, v)

    def incr(self, k: str, ex: int) -> int:
        n = int(self.get(k) or 0) + 1
        exp = self.d[k][0] if k in self.d and self.d[k][0] > time.time() else time.time() + ex
        self.d[k] = (exp, str(n))
        return n

    def delete(self, k: str) -> None:
        self.d.pop(k, None)

    def ping(self) -> None:
        return None


class RedisKV:
    def __init__(self, url: str) -> None:
        import redis
        self.r = redis.Redis.from_url(url, decode_responses=True, socket_timeout=3)

    def get(self, k: str) -> Optional[str]:
        v = self.r.get(k)
        return str(v) if v is not None else None

    def set(self, k: str, v: str, ex: int) -> None:
        self.r.set(k, v, ex=ex)

    def incr(self, k: str, ex: int) -> int:
        p = self.r.pipeline()
        p.incr(k)
        p.expire(k, ex, nx=True)
        return int(p.execute()[0])

    def delete(self, k: str) -> None:
        self.r.delete(k)

    def ping(self) -> None:
        self.r.ping()


def make_kv():
    url = os.getenv("REDIS_URL", "")
    return RedisKV(url) if url and os.getenv("GATEWAY_STORE", "postgres") != "memory" else MemoryKV()


def hash_password(password: str, salt: Optional[str] = None) -> str:
    salt = salt or secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 200_000)
    return f"pbkdf2${salt}${dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, salt, _ = stored.split("$")
    except ValueError:
        return False
    return hmac.compare_digest(hash_password(password, salt), stored)


def issue_token(kv, user: dict) -> str:
    token = secrets.token_urlsafe(32)
    kv.set(f"token:{token}", json.dumps({"user_id": user["user_id"], "username": user["username"]}), TOKEN_TTL)
    return token


def user_for_token(kv, token: str) -> Optional[dict]:
    raw = kv.get(f"token:{token}")
    return json.loads(raw) if raw else None


def allow(kv, key: str, limit: int, window_s: int) -> bool:
    bucket = int(time.time() // window_s)
    return kv.incr(f"rl:{key}:{bucket}", window_s) <= limit


def cache_key(user_id: str, idea: dict, profile_version: int, rubrics_version: str) -> str:
    """Cache key = idea + profile version + rubric version (Guide: never cache without versions)."""
    norm = " ".join(" ".join(str(idea.get(k, "")) for k in ("title", "problem", "customer", "solution")).lower().split())
    h = hashlib.sha256(norm.encode()).hexdigest()[:24]
    return f"verdict:{user_id}:{h}:p{profile_version}:{rubrics_version}"
