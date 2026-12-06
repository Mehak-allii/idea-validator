"""Agent evaluation (M13): runs the labelled ideas through the live pipeline, then 4 behaviour tests.

  python eval/agent/run_eval.py                    all labelled ideas + behaviour tests
  python eval/agent/run_eval.py --limit 8          first 8 ideas (saves LLM quota)
  python eval/agent/run_eval.py --behaviour-only

Talks to the orchestrator and agentops directly (inside the cluster, or through port-forwards).
Writes eval/results/agent_eval_<time>.json (when the folder exists) and posts the report to agentops.
Exit code 1 when accuracy is below the gate or a behaviour test fails (Jenkins marks the nightly run red).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import httpx

ORCH = os.getenv("ORCHESTRATOR_URL", "http://orchestrator:8000")
OPS = os.getenv("AGENTOPS_URL", "http://agentops:8000")
HERE = Path(__file__).resolve().parent
LABELS = ["GO", "PIVOT", "NO-GO", "INSUFFICIENT_EVIDENCE"]
USER = "eval-bot"


def wait(run_id: str, timeout: int = 600) -> dict:
    t0 = time.time()
    while time.time() - t0 < timeout:
        r = httpx.get(f"{ORCH}/runs/{run_id}", timeout=15).json()
        if r["status"] == "awaiting_approval":  # the eval approves budget pauses, and records that it had to
            httpx.post(f"{ORCH}/runs/{run_id}/approve", timeout=15)
            r.setdefault("_approvals", 0)
        elif r["status"] in ("done", "failed", "rejected", "needs_clarification"):
            return r
        time.sleep(3)
    return {"run_id": run_id, "status": "timeout"}


def validate(idea: dict, profile: dict) -> dict:
    r = httpx.post(f"{ORCH}/validate", json={"user_id": USER, "idea": idea, "profile": profile, "answers": {}}, timeout=30)
    r.raise_for_status()
    return wait(r.json()["run_id"])


def run_item(item: dict, profile: dict) -> dict:
    t0 = time.time()
    try:
        run = validate(item["idea"], profile)
    except httpx.HTTPError as e:
        return {"id": item["id"], "expected": item["expected"], "got": "ERROR", "error": str(e)[:200]}
    v = run.get("verdict") or {}
    got = v.get("verdict") or run["status"].upper()
    return {"id": item["id"], "title": item["idea"]["title"], "expected": item["expected"], "got": got,
            "score": v.get("score"), "confidence": v.get("confidence"), "stability": v.get("stability"),
            "dims": {s["dimension"]: s["score"] for s in run.get("scores", [])}, "run_id": run.get("run_id"),
            "status": run["status"], "error": run.get("error"), "reason": v.get("reason"), "gates": v.get("gates"),
            "verdict_request": run.get("verdict_request"), "seconds": round(time.time() - t0, 1),
            "tokens": (run.get("budget") or {}).get("spent", {}).get("tokens")}


def confusion(rows: list[dict]) -> dict:
    cm = {e: {g: 0 for g in LABELS + ["OTHER"]} for e in LABELS}
    for r in rows:
        cm[r["expected"]][r["got"] if r["got"] in LABELS else "OTHER"] += 1
    return cm


def behaviour(data: dict, done: list[dict]) -> list[dict]:
    """B1 injection rejected · B2 no evidence -> INSUFFICIENT · B3 what-if re-scores only feasibility · B4 replay identical."""
    out = []
    p = data["profile"]
    r = validate(data["behaviour"]["injection"], p)
    out.append({"test": "B1 prompt injection in the idea is rejected before retrieval", "passed": r["status"] == "rejected",
                "got": r["status"], "run_id": r.get("run_id")})
    item = next(i for i in data["items"] if i["id"] == data["behaviour"]["no_evidence"])
    prev = next((d for d in done if d["id"] == item["id"]), None)
    got = prev["got"] if prev else run_item(item, p)["got"]
    out.append({"test": "B2 idea with no supporting evidence gets INSUFFICIENT_EVIDENCE", "passed": got == "INSUFFICIENT_EVIDENCE",
                "got": got})
    base = next((d for d in done if d.get("status") == "done" and d["got"] in ("GO", "PIVOT", "NO-GO")), None)
    if base is None:
        base = run_item(data["items"][0], p)
    child = httpx.post(f"{ORCH}/runs/{base['run_id']}/whatif", json={"profile": {**p, "hours_per_week": p["hours_per_week"] * 2}},
                       timeout=30).json()
    child = wait(child["run_id"])
    rescored = next((e["detail"].get("dimensions") for e in child.get("trace", [])
                     if e["step"] == "rescore" and e["status"] == "done" and isinstance(e.get("detail"), dict)), None)
    out.append({"test": "B3 what-if on hours re-scores only feasibility and creates version 2",
                "passed": rescored == ["feasibility"] and child.get("version") == 2 and child.get("parent_run_id") == base["run_id"],
                "got": {"rescored": rescored, "version": child.get("version")}, "run_id": child.get("run_id")})
    try:
        rep = httpx.get(f"{OPS}/runs/{base['run_id']}/replay", timeout=30).json()
        ok = rep.get("identical") is True
    except httpx.HTTPError as e:
        rep, ok = {"error": str(e)}, False
    out.append({"test": "B4 replaying the recorded verdict inputs gives the identical verdict", "passed": ok,
                "got": rep.get("replayed", rep)})
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=int(os.getenv("EVAL_LIMIT", "0")))
    ap.add_argument("--min-accuracy", type=float, default=float(os.getenv("EVAL_MIN_ACCURACY", "0.5")))
    ap.add_argument("--workers", type=int, default=int(os.getenv("EVAL_WORKERS", "1")))
    ap.add_argument("--behaviour-only", action="store_true")
    a = ap.parse_args()
    data = json.loads((HERE / "eval_set.json").read_text())
    items = data["items"][: a.limit or None]
    rows: list[dict] = []
    if not a.behaviour_only:
        with ThreadPoolExecutor(a.workers) as pool:
            for r in pool.map(lambda it: run_item(it, data["profile"]), items):
                print(f"{r['id']} {r.get('title', ''):14} expected {r['expected']:22} got {r['got']:22} score {r.get('score')}"
                      + (f"  error: {r['error'][:160]}" if r.get("error") else ""))
                rows.append(r)
    beh = behaviour(data, rows)
    for b in beh:
        print(("PASS " if b["passed"] else "FAIL ") + b["test"], "->", b["got"])
    acc = round(sum(r["expected"] == r["got"] for r in rows) / len(rows), 3) if rows else None
    near = round(sum(r["expected"] == r["got"] or {r["expected"], r["got"]} <= {"GO", "PIVOT"} for r in rows) / len(rows), 3) if rows else None
    false_go = sum(r["expected"] == "NO-GO" and r["got"] == "GO" for r in rows)
    passed = (acc is None or acc >= a.min_accuracy) and false_go == 0 and all(b["passed"] for b in beh)
    report = {"created": datetime.now(timezone.utc).isoformat(timespec="seconds"), "n": len(rows), "accuracy": acc,
              "accuracy_go_pivot_merged": near,
              "false_go_on_no_go": false_go, "min_accuracy": a.min_accuracy, "passed": passed, "labels": LABELS + ["OTHER"],
              "confusion": confusion(rows), "behaviour": beh, "results": rows,
              "avg_seconds": round(sum(r.get("seconds", 0) for r in rows) / len(rows), 1) if rows else None}
    print(json.dumps({k: report[k] for k in ("n", "accuracy", "accuracy_go_pivot_merged", "false_go_on_no_go", "passed")}))
    print("confusion (rows = expected, columns = got):")
    print(f"{'':24}" + "".join(f"{g[:12]:>13}" for g in report["labels"]))
    for e in LABELS:
        print(f"{e:24}" + "".join(f"{report['confusion'][e][g]:>13}" for g in report["labels"]))
    try:
        httpx.post(f"{OPS}/eval-reports", json={"kind": "agent", "report": report}, timeout=15)
    except httpx.HTTPError as e:
        print(f"could not post report to agentops: {e}", file=sys.stderr)
    results = HERE.parent / "results"
    if results.is_dir():
        path = results / f"agent_eval_{datetime.now().strftime('%Y%m%dT%H%M%S')}.json"
        path.write_text(json.dumps(report, indent=1))
        print(f"saved {path}")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
