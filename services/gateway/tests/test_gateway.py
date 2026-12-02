import pytest
from fastapi.testclient import TestClient
from src import main, services

IDEA = {"title": "PayNudge", "problem": "Student freelancers forget unpaid invoices", "customer": "student freelancers",
        "solution": "WhatsApp payment reminders"}


class FakeOrch:
    def __init__(self):
        self.runs = {}
        self.calls = []

    def __call__(self, method, path, **kw):
        self.calls.append((method, path))
        if path == "/validate":
            rid = f"run_{len(self.runs)}"
            self.runs[rid] = {"run_id": rid, "user_id": kw["json"]["user_id"], "status": "done", "idea": IDEA,
                              "version": 1, "verdict": {"verdict": "GO", "score": 72,
                                                        "scores": [{"dimension": "feasibility", "score": 4}]}}
            return {"run_id": rid, "status": "queued"}
        if path.startswith("/runs/") and method == "GET":
            rid = path.split("/")[2]
            if rid not in self.runs:
                raise main.HTTPException(404, "run not found")
            return self.runs[rid]
        if path == "/runs":
            return {"runs": list(self.runs.values())}
        return {"ok": True}


@pytest.fixture
def client(monkeypatch):
    main._deps.clear()
    fake = FakeOrch()
    monkeypatch.setattr(main, "orch_call", fake)
    c = TestClient(main.app)
    c.fake = fake
    return c


def signup(c, name="mehak"):
    r = c.post("/auth/signup", json={"username": name, "password": "secret123"})
    assert r.status_code == 201
    return {"Authorization": f"Bearer {r.json()['token']}"}


def test_password_hashing():
    h = services.hash_password("pw123456")
    assert services.verify_password("pw123456", h) and not services.verify_password("nope", h)
    assert h.count("$") == 2 and "pw123456" not in h


def test_signup_login_and_duplicate(client):
    signup(client)
    assert client.post("/auth/signup", json={"username": "mehak", "password": "secret123"}).status_code == 409
    assert client.post("/auth/login", json={"username": "mehak", "password": "wrong!!"}).status_code == 401
    assert client.post("/auth/login", json={"username": "mehak", "password": "secret123"}).json()["token"]


def test_endpoints_need_login(client):
    assert client.get("/profile").status_code == 401
    assert client.post("/validate", json={"idea": IDEA}).status_code == 401


def test_profile_is_versioned(client):
    h = signup(client)
    assert client.put("/profile", json={"goal": "portfolio", "hours_per_week": 10}, headers=h).json()["version"] == 1
    assert client.put("/profile", json={"goal": "startup", "hours_per_week": 15}, headers=h).json()["version"] == 2
    assert client.get("/profile", headers=h).json()["goal"] == "startup"


def test_validate_needs_profile_then_uses_cache_keyed_by_profile_version(client):
    h = signup(client)
    assert client.post("/validate", json={"idea": IDEA}, headers=h).status_code == 400
    client.put("/profile", json={"hours_per_week": 10}, headers=h)
    first = client.post("/validate", json={"idea": IDEA}, headers=h).json()
    second = client.post("/validate", json={"idea": IDEA}, headers=h).json()
    assert first["cached"] is False and second == {"run_id": first["run_id"], "status": "done", "cached": True}
    client.put("/profile", json={"hours_per_week": 20}, headers=h)
    third = client.post("/validate", json={"idea": IDEA}, headers=h).json()
    assert third["cached"] is False and third["run_id"] != first["run_id"]


def test_cache_key_includes_versions():
    k1 = services.cache_key("u", IDEA, 1, "r1")
    assert k1 != services.cache_key("u", IDEA, 2, "r1") != services.cache_key("u", IDEA, 1, "r2")
    assert k1 == services.cache_key("u", {k: v.upper() for k, v in IDEA.items()}, 1, "r1")


def test_users_cannot_see_each_others_runs(client):
    h1 = signup(client, "a_user")
    client.put("/profile", json={}, headers=h1)
    rid = client.post("/validate", json={"idea": IDEA}, headers=h1).json()["run_id"]
    h2 = signup(client, "b_user")
    assert client.get(f"/runs/{rid}", headers=h1).status_code == 200
    assert client.get(f"/runs/{rid}", headers=h2).status_code == 404


def test_rate_limit(client, monkeypatch):
    monkeypatch.setattr(main, "RATE_PER_MIN", 3)
    h = signup(client)
    codes = [client.get("/me", headers=h).status_code for _ in range(5)]
    assert codes[:3] == [200, 200, 200] and 429 in codes


def test_compare_two_versions(client):
    h = signup(client)
    client.put("/profile", json={}, headers=h)
    a = client.post("/validate", json={"idea": IDEA, "use_cache": False}, headers=h).json()["run_id"]
    b = client.post("/validate", json={"idea": IDEA, "use_cache": False}, headers=h).json()["run_id"]
    out = client.get(f"/compare?a={a}&b={b}", headers=h).json()
    assert out["dimensions"][0] == {"dimension": "feasibility", "a": 4, "b": 4, "delta": 0}
