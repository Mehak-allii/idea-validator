"""M1+M2 gateway: API gateway: auth, profile, runs, SSE (layered routes/services/repositories)."""
import os

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

SERVICE = "gateway"
app = FastAPI(title="M1+M2 gateway")
# Only needed for local docker-compose (UI on :8080, API on :8001). On K8s both sit behind one Ingress.
app.add_middleware(CORSMiddleware, allow_origins=os.getenv("CORS_ORIGINS", "http://localhost:8080").split(","),
                   allow_methods=["*"], allow_headers=["*"])


@app.get("/health")
def health():
    """Process is alive."""
    return {"status": "ok", "service": SERVICE}


@app.get("/ready")
def ready():
    """Can serve now (later: check DB / dependencies here)."""
    return {"status": "ready", "service": SERVICE, "version": os.getenv("APP_VERSION", "dev")}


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

@app.post("/auth/register")
def gateway_0():
    # TODO: implemented in a later phase
    raise HTTPException(501, "not implemented yet")


@app.post("/auth/login")
def gateway_1():
    # TODO: implemented in a later phase
    raise HTTPException(501, "not implemented yet")


@app.get("/profile")
def gateway_2():
    # TODO: implemented in a later phase
    raise HTTPException(501, "not implemented yet")


@app.put("/profile")
def gateway_3():
    # TODO: implemented in a later phase
    raise HTTPException(501, "not implemented yet")


@app.post("/discover")
def gateway_4():
    # TODO: implemented in a later phase
    raise HTTPException(501, "not implemented yet")


@app.post("/validate")
def gateway_5():
    # TODO: implemented in a later phase
    raise HTTPException(501, "not implemented yet")


@app.get("/runs/{id}")
def gateway_6():
    # TODO: implemented in a later phase
    raise HTTPException(501, "not implemented yet")
