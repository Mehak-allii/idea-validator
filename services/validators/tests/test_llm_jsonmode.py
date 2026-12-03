from src import llm


class R:
    def __init__(self, status, body=None, text=""):
        self.status_code, self._body, self.text = status, body, text

    def json(self):
        return self._body


def test_json_mode_failure_retries_in_plain_mode(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "groq")
    monkeypatch.setenv("LLM_API_KEY", "k")
    monkeypatch.setenv("LLM_MODEL", "openai/gpt-oss-120b")
    bodies = []
    replies = [R(502, text='{"detail":"upstream returned 400: Failed to validate JSON"}'),
               R(200, {"data": {"choices": [{"message": {"content": 'Sure: {"score": 3}'}}], "usage": {}}})]
    monkeypatch.setattr(llm.httpx, "post", lambda *a, **k: bodies.append(k["json"]["json_body"]) or replies.pop(0))
    out, _ = llm.call_json("s", "u", fake=lambda: {})
    assert out == {"score": 3}
    assert "response_format" in bodies[0] and "response_format" not in bodies[1]
    assert bodies[0]["reasoning_effort"] == "low" and bodies[0]["max_tokens"] >= 2048
