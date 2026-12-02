"""M1 API gateway + M2 profile/session/cache (routes layer). The browser talks only to this service.

Auth: POST /auth/signup|login -> bearer token (Redis). Rate limits per user. Validations are cached by
idea + profile version + rubric version. Run progress is proxied as Server-Sent Events.
"""
from __future__ import annotations

import os
from typing import Literal, Optional

import httpx
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from . import services
from .repositories import make_repo

SERVICE = "gateway"
ORCH = os.getenv("ORCHESTRATOR_URL", "http://orchestrator:8000")
RUBRICS_VERSION = os.getenv("RUBRICS_VERSION", "r1")
RATE_PER_MIN = int(os.getenv("RATE_LIMIT_PER_MIN", "120"))
VALIDATIONS_PER_HOUR = int(os.getenv("VALIDATIONS_PER_HOUR", "30"))
app = FastAPI(title="M1 API gateway + M2 profile/session/cache")
# Only needed for local docker-compose (UI on :8080, API on :8001). On K8s both sit behind one Ingress.
app.add_middleware(CORSMiddleware, allow_origins=os.getenv("CORS_ORIGINS", "http://localhost:8080").split(","),
                   allow_methods=["*"], allow_headers=["*"])
_deps: dict = {}


def repo():
    if "repo" not in _deps:
        _deps["repo"] = make_repo()
    return _deps["repo"]


def kv():
    if "kv" not in _deps:
        _deps["kv"] = services.make_kv()
    return _deps["kv"]


def orch_call(method: str, path: str, **kw):
    try:
        r = httpx.request(method, f"{ORCH}{path}", timeout=60, **kw)
    except httpx.HTTPError as e:
        raise HTTPException(502, f"orchestrator unreachable: {e.__class__.__name__}")
    if r.status_code >= 400:
        is_json = r.headers.get("content-type", "").startswith("application/json")
        raise HTTPException(r.status_code, r.json().get("detail", r.text) if is_json else r.text)
    return r.json()


def current_user(authorization: str = Header(default="")) -> dict:
    token = authorization.removeprefix("Bearer ").strip()
    user = services.user_for_token(kv(), token) if token else None
    if not user:
        raise HTTPException(401, "login required")
    if not services.allow(kv(), f"req:{user['user_id']}", RATE_PER_MIN, 60):
        raise HTTPException(429, "rate limit: too many requests, slow down")
    repo().touch_session(token[:16], user["user_id"])
    return user


class Credentials(BaseModel):
    username: str = Field(min_length=3, max_length=40, pattern=r"^[A-Za-z0-9_.-]+$")
    password: str = Field(min_length=6, max_length=128)


class Profile(BaseModel):
    goal: Literal["startup", "portfolio", "course_project"] = "portfolio"
    hours_per_week: float = Field(default=10, gt=0, le=80)
    weeks_available: float = Field(default=12, gt=0, le=52)
    team_size: int = Field(default=1, ge=1, le=10)
    skills: list[str] = []
    compute: str = "laptop"
    interests: list[str] = []


class Idea(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    problem: str = ""
    customer: str = ""
    solution: str = ""


class ValidateBody(BaseModel):
    idea: Idea
    use_cache: bool = True


class DiscoverBody(BaseModel):
    n: int = Field(default=4, ge=1, le=8)
    niche: Optional[str] = None


# ---------------------------------------------------------------- health
@app.get("/health")
def health():
    return {"status": "ok", "service": SERVICE}


@app.get("/ready")
def ready():
    try:
        repo().ping()
        kv().ping()
    except Exception as e:
        raise HTTPException(503, f"dependency not ready: {e.__class__.__name__}")
    return {"status": "ready", "service": SERVICE, "version": os.getenv("APP_VERSION", "dev")}


# ---------------------------------------------------------------- auth + profile
@app.post("/auth/signup", status_code=201)
def signup(c: Credentials):
    user = repo().create_user(c.username, services.hash_password(c.password))
    if not user:
        raise HTTPException(409, "username already taken")
    return {"token": services.issue_token(kv(), user), "user": user}


@app.post("/auth/login")
def login(c: Credentials):
    if not services.allow(kv(), f"login:{c.username}", 10, 60):
        raise HTTPException(429, "too many login attempts")
    u = repo().user_by_name(c.username)
    if not u or not services.verify_password(c.password, u["password_hash"]):
        raise HTTPException(401, "wrong username or password")
    user = {"user_id": u["user_id"], "username": u["username"]}
    return {"token": services.issue_token(kv(), user), "user": user}


@app.get("/me")
def me(user: dict = Depends(current_user)):
    return {**user, "profile": repo().latest_profile(user["user_id"])}


@app.get("/profile")
def get_profile(user: dict = Depends(current_user)):
    p = repo().latest_profile(user["user_id"])
    if not p:
        raise HTTPException(404, "no profile yet")
    return p


@app.put("/profile")
def put_profile(p: Profile, user: dict = Depends(current_user)):
    v = repo().save_profile(user["user_id"], p.model_dump())
    return {"version": v, **p.model_dump()}


def require_profile(user: dict) -> dict:
    p = repo().latest_profile(user["user_id"])
    if not p:
        raise HTTPException(400, "set up your profile first")
    return p


# ---------------------------------------------------------------- runs
@app.post("/validate", status_code=202)
def validate(body: ValidateBody, user: dict = Depends(current_user)):
    p = require_profile(user)
    key = services.cache_key(user["user_id"], body.idea.model_dump(), p["version"], RUBRICS_VERSION)
    cached = kv().get(key) if body.use_cache else None
    if cached:
        try:
            run = orch_call("GET", f"/runs/{cached}")
            if run["status"] == "done":
                return {"run_id": cached, "status": "done", "cached": True}
        except HTTPException:
            pass
    if not services.allow(kv(), f"val:{user['user_id']}", VALIDATIONS_PER_HOUR, 3600):
        raise HTTPException(429, "rate limit: too many validations this hour")
    profile = {k: v for k, v in p.items() if k != "version"}
    out = orch_call("POST", "/validate", json={"user_id": user["user_id"], "idea": body.idea.model_dump(),
                                               "profile": profile, "profile_version": p["version"]})
    kv().set(key, out["run_id"], services.CACHE_TTL)
    return {**out, "cached": False}


@app.post("/discover", status_code=202)
def discover(body: DiscoverBody, user: dict = Depends(current_user)):
    p = require_profile(user)
    profile = {k: v for k, v in p.items() if k != "version"}
    return orch_call("POST", "/discover", json={"user_id": user["user_id"], "profile": profile, "n": body.n, "niche": body.niche})


def owned_run(run_id: str, user: dict) -> dict:
    run = orch_call("GET", f"/runs/{run_id}")
    if run["user_id"] != user["user_id"]:
        raise HTTPException(404, "run not found")
    return run


@app.get("/runs/{run_id}")
def get_run(run_id: str, user: dict = Depends(current_user)):
    return owned_run(run_id, user)


@app.get("/runs/{run_id}/events")
async def run_events(run_id: str, after: int = -1, token: str = ""):
    """SSE cannot send headers from EventSource, so the token may come as a query parameter."""
    user = current_user(f"Bearer {token}")
    owned_run(run_id, user)

    async def relay():
        async with httpx.AsyncClient(timeout=None) as client:
            async with client.stream("GET", f"{ORCH}/runs/{run_id}/events", params={"after": after}) as r:
                async for chunk in r.aiter_raw():
                    yield chunk
    return StreamingResponse(relay(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.post("/runs/{run_id}/approve")
def approve(run_id: str, user: dict = Depends(current_user)):
    owned_run(run_id, user)
    return orch_call("POST", f"/runs/{run_id}/approve")


@app.post("/runs/{run_id}/answers")
def answers(run_id: str, body: dict, user: dict = Depends(current_user)):
    owned_run(run_id, user)
    return orch_call("POST", f"/runs/{run_id}/answers", json={"answers": body.get("answers", body)})


@app.post("/runs/{run_id}/whatif", status_code=202)
def whatif(run_id: str, body: dict, user: dict = Depends(current_user)):
    owned_run(run_id, user)
    return orch_call("POST", f"/runs/{run_id}/whatif", json={"profile": body.get("profile"), "idea": body.get("idea")})


@app.post("/runs/{run_id}/challenge")
def challenge(run_id: str, body: dict, user: dict = Depends(current_user)):
    owned_run(run_id, user)
    return orch_call("POST", f"/runs/{run_id}/challenge", json=body)


@app.get("/history")
def history(kind: Optional[str] = None, user: dict = Depends(current_user)):
    params = {"user_id": user["user_id"], **({"kind": kind} if kind else {})}
    return orch_call("GET", "/runs", params=params)


@app.get("/compare")
def compare(a: str, b: str, user: dict = Depends(current_user)):
    ra, rb = owned_run(a, user), owned_run(b, user)
    sa = {s["dimension"]: s for s in (ra.get("verdict") or {}).get("scores", ra.get("scores", []))}
    sb = {s["dimension"]: s for s in (rb.get("verdict") or {}).get("scores", rb.get("scores", []))}
    dims = [{"dimension": d, "a": sa.get(d, {}).get("score"), "b": sb.get(d, {}).get("score"),
             "delta": round((sb.get(d, {}).get("score") or 0) - (sa.get(d, {}).get("score") or 0), 2)} for d in sorted(set(sa) | set(sb))]
    va, vb = ra.get("verdict") or {}, rb.get("verdict") or {}
    def side(rid: str, r: dict, v: dict) -> dict:
        return {"run_id": rid, "version": r.get("version"), "verdict": v.get("verdict"), "score": v.get("score"),
                "title": r.get("idea", {}).get("title")}
    return {"a": side(a, ra, va), "b": side(b, rb, vb), "dimensions": dims}


# ---------------------------------------------------------------- Phase 1 smoke path (kept)
DEMO_REQUEST = {
    "idea_id": "demo_idea", "version": 1, "run_id": "run_demo",
    "profile": {"goal": "portfolio", "hours_per_week": 10, "weeks_available": 12, "team_size": 2},
    "gates": {"n_sources": 5, "n_platforms": 2, "est_effort_hours": 100},
    "scores": [
        {"dimension": d, "score": s, "confidence": 0.8, "evidence_ids": [f"card_demo#{d}"]}
        for d, s in [("demand_pain", 3.5), ("competition", 2.0), ("differentiation", 3.0),
                     ("feasibility", 4.0), ("risk", 3.5), ("learning", 4.5)]
    ],
}


@app.get("/verdict/demo")
def verdict_demo():
    """Phase 1 end-to-end check: gateway -> verdict engine (worked example, expect score 70.5)."""
    url = os.getenv("VERDICT_URL", "http://verdict:8000")
    try:
        r = httpx.post(f"{url}/verdict", json=DEMO_REQUEST, timeout=5)
        r.raise_for_status()
    except httpx.HTTPError as e:
        raise HTTPException(502, f"verdict service unreachable: {e}")
    return r.json()
