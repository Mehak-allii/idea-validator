"""Dataset helpers (pure functions, unit-tested): examples, split by idea, abstain augmentation, coverage."""
from __future__ import annotations

import random
from collections import Counter

from .prompt import DIMENSIONS, messages

PROFILES = [
    {"goal": "portfolio", "hours_per_week": 10, "weeks_available": 12, "team_size": 2, "skills": ["python", "react"]},
    {"goal": "startup", "hours_per_week": 20, "weeks_available": 16, "team_size": 3, "skills": ["typescript", "sql", "design"]},
    {"goal": "course_project", "hours_per_week": 6, "weeks_available": 10, "team_size": 2, "skills": ["java"]},
    {"goal": "portfolio", "hours_per_week": 3, "weeks_available": 6, "team_size": 1, "skills": ["html"]},
]


def card_to_idea(card: dict) -> dict:
    return {"title": card["name"], "problem": card.get("summary", ""), "customer": "",
            "solution": (card.get("text") or "")[:300]}


def example(idea_id: str, idea: dict, profile: dict, evidence: list[dict], dimension: str, rubric: dict,
            target: dict, source: str) -> dict:
    return {"id": f"{idea_id}:{dimension}", "idea_id": idea_id, "dimension": dimension, "idea": idea, "profile": profile,
            "evidence": evidence, "messages": messages(idea, profile, evidence, dimension, rubric),
            "target": target, "label_source": source, "checked": False}


def abstain_variant(ex: dict, unrelated: list[dict], rubric: dict) -> dict:
    """Same idea with unrelated evidence -> the right answer is to abstain (teaches 'no evidence, no score')."""
    return {**example(ex["idea_id"] + "_noev", ex["idea"], ex["profile"], unrelated, ex["dimension"], rubric,
                      {"score": 0.0, "confidence": 0.0, "evidence_ids": [], "reason": "no supporting evidence"},
                      "rule:abstain-augmentation")}


def split_by_idea(examples: list[dict], test_share: float = 0.2, seed: int = 42) -> tuple[list[dict], list[dict]]:
    """No idea appears in both splits (augmented variants follow their original idea)."""
    base_ids = sorted({e["idea_id"].removesuffix("_noev") for e in examples})
    rnd = random.Random(seed)
    rnd.shuffle(base_ids)
    test_ids = set(base_ids[: max(1, int(len(base_ids) * test_share))])
    test = [e for e in examples if e["idea_id"].removesuffix("_noev") in test_ids]
    train = [e for e in examples if e["idea_id"].removesuffix("_noev") not in test_ids]
    return train, test


def coverage(examples: list[dict]) -> dict:
    by_dim = Counter(e["dimension"] for e in examples)
    by_level = Counter(int(round(e["target"]["score"])) for e in examples)
    return {"n": len(examples), "by_dimension": {d: by_dim.get(d, 0) for d in DIMENSIONS},
            "by_level": {lvl: by_level.get(lvl, 0) for lvl in range(6)}}


def to_chat(ex: dict) -> dict:
    """Training format: system + user + assistant(JSON target)."""
    import json
    return {"messages": ex["messages"] + [{"role": "assistant", "content": json.dumps(ex["target"])}]}
