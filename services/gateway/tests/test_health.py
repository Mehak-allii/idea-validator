from fastapi.testclient import TestClient
from src.main import app


def test_health_and_ready():
    c = TestClient(app)
    assert c.get("/health").json()["status"] == "ok"
    assert c.get("/ready").status_code == 200
