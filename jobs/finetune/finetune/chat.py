"""OpenAI-compatible chat client for Groq (hosted) and llama.cpp server (base / fine-tuned)."""
from __future__ import annotations

import json
import os
import re
import time
from typing import Optional

import httpx

from .prompt import JSON_SCHEMA

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"


class ChatError(RuntimeError):
    pass


JSON_RE = re.compile(r"\{.*\}", re.S)


def parse(text: str) -> dict | None:
    try:
        return json.loads(text)
    except (json.JSONDecodeError, TypeError):
        m = JSON_RE.search(text or "")
        try:
            return json.loads(m.group(0)) if m else None
        except json.JSONDecodeError:
            return None


def chat_json(messages: list[dict], url: str = GROQ_URL, model: Optional[str] = None, api_key: Optional[str] = None,
              max_tokens: int = 200, schema: bool = False, retries: int = 4) -> tuple[dict, dict]:
    """Returns (parsed_json, info) where info has latency_ms, tokens, valid_json and raw text."""
    body: dict = {"model": model or os.getenv("DRAFT_MODEL", "openai/gpt-oss-120b"), "messages": messages,
                  "temperature": 0, "max_tokens": max_tokens}
    body["response_format"] = {"type": "json_object", "schema": JSON_SCHEMA} if schema else {"type": "json_object"}
    if "gpt-oss" in body["model"] or "qwen3" in body["model"]:
        # hosted reasoning model: think briefly and leave room for the JSON answer
        body["reasoning_effort"] = "low"
        body["max_tokens"] = max(max_tokens, 2048)
    headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
    for attempt in range(retries + 1):
        t0 = time.time()
        try:
            r = httpx.post(url, json=body, headers=headers, timeout=120)
        except httpx.HTTPError as e:
            if attempt == retries:
                raise ChatError(f"unreachable: {e}") from e
            time.sleep(2 ** attempt)
            continue
        if r.status_code == 429 and attempt < retries:
            time.sleep(min(60.0, float(r.headers.get("retry-after", 0) or 0) or 5 * (attempt + 1)))
            continue
        if r.status_code == 429:
            raise ChatError(f"rate limited: {r.text[:160]}")
        if r.status_code == 400 and "json" in r.text.lower() and "response_format" in body and attempt < retries:
            body.pop("response_format")  # Groq JSON mode rejected the answer: retry in plain mode and parse the text
            continue
        if r.status_code >= 400:
            raise ChatError(f"HTTP {r.status_code}: {r.text[:200]}")
        data = r.json()
        text = data["choices"][0]["message"]["content"]
        usage = data.get("usage") or {}
        info = {"latency_ms": int((time.time() - t0) * 1000), "prompt_tokens": usage.get("prompt_tokens", 0),
                "completion_tokens": usage.get("completion_tokens", 0), "raw": text}
        out = parse(text)
        return (out, {**info, "valid_json": True}) if isinstance(out, dict) else ({}, {**info, "valid_json": False})
    raise ChatError("rate limited")
