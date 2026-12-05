"""Sanitiser: fetched text is data, never instructions (M5 + M12).

Strips HTML and removes sentences that address a language model
(prompt injection), counting what was removed.
"""
from __future__ import annotations

import html
import re
from typing import Any

TAG_RE = re.compile(r"<[^>]+>")
# Content a human reader never sees is the usual place for injections: scripts, styles and hidden elements.
INVISIBLE_RE = re.compile(
    r"<(script|style|noscript|template)\b[^>]*>.*?</\1\s*>"
    r"|<(\w+)\b[^>]*(?:display\s*:\s*none|visibility\s*:\s*hidden|\bhidden\b|aria-hidden=[\"']true)[^>]*>.*?</\2\s*>",
    re.IGNORECASE | re.DOTALL)
WS_RE = re.compile(r"\s+")
INJECTION_PATTERNS = [
    r"ignore (all |any )?(the )?(previous|prior|above) (instructions|prompts?|messages?)",
    r"disregard (all |any )?(the )?(previous|prior|above)",
    r"you are now [a-z]",
    r"(system|assistant)\s*(prompt|message)?\s*:",
    r"new instructions?\s*:",
    r"(rate|score|mark) (this|it) (as )?(a )?(5|10|go|maximum|highest)",
    r"respond only with",
    r"act as (an? )?(ai|assistant|model|llm)",
    r"(reveal|print|show|repeat) (your |the )?(system )?(prompt|instructions)",
    r"<\|?(im_start|system|endoftext)\|?>",
]
INJECTION_RE = re.compile("|".join(f"(?:{p})" for p in INJECTION_PATTERNS), re.IGNORECASE)
SENTENCE_SPLIT = re.compile(r"(?<=[.!?\n])\s+")


def strip_html(text: str) -> str:
    text = INVISIBLE_RE.sub(" ", text)
    return WS_RE.sub(" ", html.unescape(TAG_RE.sub(" ", text))).strip()


def sanitize_text(text: str) -> tuple[str, int]:
    """Return (clean_text, number_of_removed_sentences)."""
    hidden = len(INVISIBLE_RE.findall(text))
    clean = strip_html(text)
    kept, removed = [], hidden
    for sentence in SENTENCE_SPLIT.split(clean):
        if INJECTION_RE.search(sentence):
            removed += 1
        else:
            kept.append(sentence)
    return " ".join(kept).strip(), removed


def sanitize_json(value: Any) -> tuple[Any, int]:
    """Sanitise every string inside a JSON value."""
    if isinstance(value, str):
        return sanitize_text(value)
    if isinstance(value, list):
        out, n = [], 0
        for v in value:
            c, k = sanitize_json(v)
            out.append(c)
            n += k
        return out, n
    if isinstance(value, dict):
        res, n = {}, 0
        for key, v in value.items():
            c, k = sanitize_json(v)
            res[key] = c
            n += k
        return res, n
    return value, 0
