"""M10t step 3: compare base vs fine-tuned vs hosted on the hand-checked test set.

  python -m finetune.evaluate --base http://localhost:8081 --tuned http://localhost:8082

Writes eval/results/finetune_comparison.md (the table for the report) and .json (all predictions).
Metrics: mean absolute error vs human labels, share within 1 point, valid-JSON rate, share of answers
whose evidence ids are all real, mean latency, cost.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from statistics import mean

from .chat import GROQ_URL, ChatError, chat_json
from .prompt import clean

ROOT = Path(__file__).resolve().parents[3]
PRICE_IN, PRICE_OUT = float(os.getenv("LLM_PRICE_IN_PER_M", "0.15")), float(os.getenv("LLM_PRICE_OUT_PER_M", "0.60"))


def predict(ex: dict, system: str, url: str, key: str | None) -> dict:
    known = {e["evidence_id"] for e in ex["evidence"]}
    try:
        out, info = chat_json(ex["messages"], url=url, api_key=key, schema=(system != "hosted"),
                              model=None if system == "hosted" else "local")
    except ChatError as e:
        return {"error": str(e), "valid_json": False, "latency_ms": None, "cost": 0.0}
    raw_ids = out.get("evidence_ids", []) if info["valid_json"] else []
    pred = clean(out, known, ex["dimension"]) if info["valid_json"] and "score" in out else None
    cost = (info["prompt_tokens"] * PRICE_IN + info["completion_tokens"] * PRICE_OUT) / 1e6 if system == "hosted" else 0.0
    return {"pred": pred, "valid_json": bool(info["valid_json"] and pred is not None), "latency_ms": info["latency_ms"],
            "ids_real": bool(raw_ids) and all(i in known for i in raw_ids), "cost": cost}


def metrics(rows: list[dict]) -> dict:
    ok = [r for r in rows if r["valid_json"]]
    errs = [abs(r["pred"]["score"] - r["target"]) for r in ok]
    cited = [r for r in ok if r["target"] > 0]
    return {
        "n": len(rows),
        "mae": round(mean(errs), 3) if errs else None,
        "within_1": round(sum(e <= 1 for e in errs) / len(errs), 3) if errs else None,
        "valid_json": round(len(ok) / len(rows), 3) if rows else None,
        "real_evidence_ids": round(sum(r.get("ids_real", False) for r in cited) / len(cited), 3) if cited else None,
        "latency_ms": int(mean(r["latency_ms"] for r in ok)) if ok else None,
        "cost_usd_per_100": round(100 * mean(r["cost"] for r in rows), 4) if rows else None,
    }


def table(results: dict) -> str:
    head = ("| System | MAE ↓ | Within 1 ↑ | Valid JSON ↑ | Real evidence ids ↑ | Latency (ms) | Cost / 100 scores |\n"
            "|---|---|---|---|---|---|---|\n")
    lines = [f"| {s} | {m['mae']} | {m['within_1']} | {m['valid_json']} | {m['real_evidence_ids']} | {m['latency_ms']} "
             f"| ${m['cost_usd_per_100']} |" for s, m in results.items()]
    return head + "\n".join(lines) + "\n"


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--base", help="llama.cpp server with the base model, e.g. http://localhost:8081")
    p.add_argument("--tuned", help="llama.cpp server with the fine-tuned model, e.g. http://localhost:8082")
    p.add_argument("--no-hosted", action="store_true")
    p.add_argument("--only-checked", action="store_true", default=True)
    a = p.parse_args()
    test = [json.loads(line) for line in (ROOT / "data" / "finetune" / "test.jsonl").open()]
    if a.only_checked:
        test = [t for t in test if t.get("checked")] or test
    systems: dict[str, tuple[str, str | None, str]] = {}
    if a.base:
        systems["base (Qwen2.5-1.5B)"] = (f"{a.base}/v1/chat/completions", None, "base")
    if a.tuned:
        systems["fine-tuned (LoRA)"] = (f"{a.tuned}/v1/chat/completions", None, "tuned")
    if not a.no_hosted:
        systems[f"hosted ({os.getenv('DRAFT_MODEL', 'openai/gpt-oss-120b')})"] = (GROQ_URL, os.environ.get("LLM_API_KEY"), "hosted")
    results, preds = {}, {}
    for name, (url, key, kind) in systems.items():
        rows = []
        for i, ex in enumerate(test):
            r = predict(ex, kind, url, key)
            rows.append({"id": ex["id"], "dimension": ex["dimension"], "target": ex["target"]["score"], **r})
            print(f"{name}: {i + 1}/{len(test)}", end="\r")
        print()
        results[name], preds[name] = metrics(rows), rows
    out = ROOT / "eval" / "results"
    out.mkdir(parents=True, exist_ok=True)
    md = f"# Fine-tuning comparison ({len(test)} hand-checked test examples)\n\n" + table(results)
    if "fine-tuned (LoRA)" in preds and "base (Qwen2.5-1.5B)" in preds:
        worse = [(t, b) for t, b in zip(preds["fine-tuned (LoRA)"], preds["base (Qwen2.5-1.5B)"])
                 if t["valid_json"] and b["valid_json"] and abs(t["pred"]["score"] - t["target"]) > abs(b["pred"]["score"] - b["target"])]
        by_dim: dict[str, int] = {}
        for t, _ in worse:
            by_dim[t["dimension"]] = by_dim.get(t["dimension"], 0) + 1
        md += f"\nCases where fine-tuning did worse than the base model: {len(worse)} (by dimension: {by_dim}).\n"
        if worse:
            t, b = worse[0]
            md += f"Example: {t['id']} — human {t['target']}, base {b['pred']['score']}, fine-tuned {t['pred']['score']}.\n"
    (out / "finetune_comparison.md").write_text(md)
    (out / "finetune_comparison.json").write_text(json.dumps({"metrics": results, "predictions": preds}, indent=1))
    print(md)
    return 0


if __name__ == "__main__":
    sys.exit(main())
