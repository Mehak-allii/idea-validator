import httpx
from fastapi.testclient import TestClient
from src import main


def test_verdict_demo_reports_502_when_verdict_down(monkeypatch):
    def boom(*a, **k):
        raise httpx.ConnectError("down")
    monkeypatch.setattr(main.httpx, "post", boom)
    assert TestClient(main.app).get("/verdict/demo").status_code == 502
