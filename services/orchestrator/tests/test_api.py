import os

os.environ["ORCH_STORE"] = "memory"

from fastapi.testclient import TestClient  # noqa: E402
from src import main  # noqa: E402
from src.engine import Orchestrator  # noqa: E402
from src.store import MemoryStore  # noqa: E402

from tests.test_orchestrator import IDEA, PROFILE, FakeClients  # noqa: E402


def test_validate_then_stream_events_and_history():
    main._orch["o"] = Orchestrator(MemoryStore(), c=FakeClients())
    c = TestClient(main.app)
    rid = c.post("/validate", json={"user_id": "u1", "idea": IDEA, "profile": PROFILE}).json()["run_id"]
    body = c.get(f"/runs/{rid}/events").text
    assert "event: step" in body and '"step": "verdict"' in body and "event: end" in body and '"status": "done"' in body
    assert c.get("/runs", params={"user_id": "u1"}).json()["runs"][0]["verdict"] == "GO"
    assert c.post(f"/runs/{rid}/approve").status_code == 409
    w = c.post(f"/runs/{rid}/whatif", json={"profile": {"hours_per_week": 30}}).json()
    assert w["version"] == 2
    assert c.get("/runs/nope").status_code == 404
