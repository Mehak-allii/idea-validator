"""Hosted-LLM client. Calls go through M5 (the only service with internet access), which adds
the API key and caches identical requests (useful for replay). LLM_PROVIDER=fake, or no key,
uses the caller's deterministic fallback so tests and offline demos still work."""
from __future__ import annotations

import json
import os
import re
from typing import Any, Callable, Optional

import httpx

TOOLS_URL = os.getenv("TOOLS_URL", "http://tools:8000")
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
JSON_RE = re.compile(r"\{.*\}", re.S)


class LLMError(RuntimeError):
    pass


def provider() -> str:
    """groq (default) or fake. Without an API key configured, fall back to fake."""
    p = os.getenv("LLM_PROVIDER", "groq").lower()
    return "fake" if p == "fake" or not os.getenv("LLM_API_KEY", "").strip() else p


def model_name() -> str:
    return "fake-heuristic" if provider() == "fake" else os.getenv("LLM_MODEL", "llama-3.3-70b-versatile")


def cost_usd(usage: dict) -> float:
    pin = float(os.getenv("LLM_PRICE_IN_PER_M", "0.59"))
    pout = float(os.getenv("LLM_PRICE_OUT_PER_M", "0.79"))
    return usage.get("prompt_tokens", 0) / 1e6 * pin + usage.get("completion_tokens", 0) / 1e6 * pout


def parse_json(text: str) -> dict:
    try:
        return json.loads(text)
    except (json.JSONDecodeError, TypeError):
        m = JSON_RE.search(text or "")
        if not m:
            raise LLMError("no JSON object in model output")
        return json.loads(m.group(0))


def request_body(messages: list[dict], max_tokens: int, json_mode: bool) -> dict:
    model = model_name()
    body: dict[str, Any] = {"model": model, "messages": messages, "temperature": 0, "max_tokens": max_tokens}
    if "gpt-oss" in model or "qwen3" in model:
        # reasoning models spend output tokens on thinking first; keep it short and leave room for the JSON
        body["reasoning_effort"] = "low"
        body["max_tokens"] = max(max_tokens, 2048)
    if json_mode:
        body["response_format"] = {"type": "json_object"}
    return body


def call_json(system: str, user: str, fake: Callable[[], dict], max_tokens: int = 700,
              validate: Optional[Callable[[dict], Any]] = None, caller: str = "agent") -> tuple[dict, dict]:
    """Return (json_dict, usage). Retries once with the validation error, then raises LLMError."""
    if provider() == "fake":
        out = fake()
        if validate:
            validate(out)
        return out, {"prompt_tokens": 0, "completion_tokens": 0, "model": model_name(), "cost_usd": 0.0}
    messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    total = {"prompt_tokens": 0, "completion_tokens": 0}
    last_err = ""
    json_mode = True
    for attempt in range(2):
        body = request_body(messages, max_tokens, json_mode)
        try:
            r = httpx.post(f"{TOOLS_URL}/fetch", timeout=90, json={
                "url": GROQ_URL, "method": "POST", "json_body": body, "caller": caller, "cache_ttl_s": 86400})
        except httpx.HTTPError as e:
            raise LLMError(f"tool layer unreachable: {e}") from e
        if r.status_code != 200:
            if json_mode and "json" in r.text.lower() and attempt == 0:
                # Groq rejects the answer itself when JSON mode fails; retry once in plain mode and parse the text
                json_mode, last_err = False, r.text[:200]
                continue
            raise LLMError(f"LLM call refused: {r.status_code} {r.text[:200]}")
        data = r.json()["data"]
        usage = data.get("usage") or {}
        total["prompt_tokens"] += int(usage.get("prompt_tokens", 0))
        total["completion_tokens"] += int(usage.get("completion_tokens", 0))
        content = ((data.get("choices") or [{}])[0].get("message") or {}).get("content", "")
        try:
            out = parse_json(content)
            if validate:
                validate(out)
            return out, {**total, "model": model_name(), "cost_usd": round(cost_usd(total), 6)}
        except Exception as e:  # invalid JSON or schema: retry once, telling the model what was wrong
            last_err = str(e)[:300]
            messages = messages + [{"role": "assistant", "content": content[:2000]},
                                   {"role": "user", "content": f"Your output was invalid: {last_err}. Reply with valid JSON only."}]
    raise LLMError(f"invalid model output after retry: {last_err}")
