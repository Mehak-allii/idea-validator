from fastapi.testclient import TestClient
from src.main import app

from tests.test_engine import make_req


def test_verdict_endpoint():
    c = TestClient(app)
    r = c.post("/verdict", json=make_req().model_dump())
    assert r.status_code == 200 and r.json()["verdict"] == "GO"


def test_health():
    assert TestClient(app).get("/health").json()["status"] == "ok"
