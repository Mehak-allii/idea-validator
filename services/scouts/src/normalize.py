"""Turn raw source items into idea cards (Guide 2.1)."""
from __future__ import annotations

import hashlib
import re
from datetime import datetime, timezone
from typing import Optional

NICHE_KEYWORDS: dict[str, list[str]] = {
    "devtools": ["developer", "devtool", "api", "cli", "ide", "debug", "deploy", "ci/cd", "git", "sdk", "code review"],
    "ai": ["ai", "llm", "gpt", "machine learning", "ml", "agent", "chatbot", "neural", "rag"],
    "education": ["education", "learn", "student", "course", "teacher", "tutor", "school", "quiz", "study"],
    "productivity": ["productivity", "todo", "task", "notes", "calendar", "workflow", "focus", "habit"],
    "fintech": ["finance", "fintech", "payment", "invoice", "budget", "accounting", "expense", "bank", "crypto"],
    "health": ["health", "fitness", "medical", "mental", "doctor", "patient", "wellness", "sleep"],
    "ecommerce": ["ecommerce", "e-commerce", "shop", "store", "retail", "marketplace", "seller"],
    "marketing": ["marketing", "seo", "social media", "newsletter", "email campaign", "ads", "analytics"],
    "security": ["security", "privacy", "password", "auth", "encryption", "vulnerability"],
    "data": ["database", "data", "dashboard", "sql", "etl", "spreadsheet", "visualization"],
    "design": ["design", "figma", "ui", "ux", "icon", "font", "mockup"],
    "hr": ["hiring", "recruit", "resume", "job", "interview", "hr", "payroll"],
}
WORD_RE = re.compile(r"[a-z0-9/+-]+")


def card_id(url: str) -> str:
    return "card_" + hashlib.sha1(url.strip().lower().encode()).hexdigest()[:10]


def tag_niches(text: str, extra: Optional[list[str]] = None) -> list[str]:
    low = text.lower()
    words = set(WORD_RE.findall(low))
    words |= {w[:-1] for w in words if w.endswith('s') and len(w) > 3}
    tags = set()
    for niche, kws in NICHE_KEYWORDS.items():
        for kw in kws:
            if (" " in kw and kw in low) or kw in words:
                tags.add(niche)
                break
    for t in extra or []:
        t = t.lower().strip()
        for niche, kws in NICHE_KEYWORDS.items():
            if t == niche or t in kws:
                tags.add(niche)
    return sorted(tags) or ["general"]


def make_card(*, name: str, summary: str, url: str, source: str, published_at: Optional[str],
              body: str = "", problem: str = "", customer: str = "", extra_tags: Optional[list[str]] = None,
              stage: str = "unknown", funding_usd: Optional[int] = None) -> dict:
    name = (name or "").strip()[:200]
    summary = (summary or "").strip()[:500]
    body = (body or "").strip()[:4000]
    text = ". ".join(p for p in [name, summary, body] if p)
    return {
        "id": card_id(url),
        "name": name,
        "summary": summary,
        "problem": problem,
        "customer": customer,
        "niche_tags": tag_niches(text, extra_tags),
        "stage": stage,
        "funding_usd": funding_usd,
        "source": source,
        "url": url.strip(),
        "published_at": (published_at or "")[:10] or None,
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "text": text,
    }
