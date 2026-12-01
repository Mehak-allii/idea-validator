"""Versioned rubrics (rubrics/*.json), mounted from a ConfigMap in Kubernetes."""
from __future__ import annotations

import json
import os
from functools import lru_cache
from pathlib import Path


def rubrics_dir() -> Path:
    env = os.getenv("RUBRICS_DIR")
    if env:
        return Path(env)
    local = Path(__file__).resolve().parents[3] / "rubrics"
    return local if local.exists() else Path("/app/rubrics")


@lru_cache(maxsize=4)
def load_all() -> dict[str, dict]:
    out = {}
    for f in sorted(rubrics_dir().glob("*.json")):
        r = json.loads(f.read_text())
        out[r["dimension"]] = r
    return out


def version() -> str:
    versions = {r["version"] for r in load_all().values()}
    return ",".join(sorted(versions)) or os.getenv("RUBRICS_VERSION", "r1")


def as_prompt(dimension: str) -> str:
    r = load_all()[dimension]
    anchors = "\n".join(f"  {k}: {v}" for k, v in r["anchors"].items())
    examples = "\n".join(f"  {e['score']}: {e['example']}" for e in r["examples"])
    return f"Dimension '{dimension}' ({r['version']}): {r['question']}\nAnchors:\n{anchors}\nExamples:\n{examples}"
