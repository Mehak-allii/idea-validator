"""Threshold tuning: replay the verdict thresholds (T_go, T_no) over saved eval results and print a confusion
matrix per setting. Gate verdicts (INSUFFICIENT_EVIDENCE, gate NO-GO) do not depend on the thresholds.

  python eval/agent/tune_thresholds.py eval/results/agent_eval_*.json

Writes eval/results/threshold_tuning.md. The best setting is the one with the highest accuracy; ties go
to the setting closest to the current config (config/verdict.json), so we do not move thresholds for nothing.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LABELS = ["GO", "PIVOT", "NO-GO", "INSUFFICIENT_EVIDENCE"]
FIRST_FIVE = ["demand_pain", "competition", "differentiation", "feasibility", "risk"]


def classify(row: dict, t_go: float, t_no: float, floor: float) -> str:
    if row.get("score") is None or row["got"] not in ("GO", "PIVOT", "NO-GO"):
        return row["got"]          # decided by a gate, thresholds do not apply
    if row["score"] < t_no:
        return "NO-GO"
    breach = any(row.get("dims", {}).get(d, 5) < floor for d in FIRST_FIVE)
    return "GO" if row["score"] >= t_go and not breach else "PIVOT"


def confusion(rows: list[dict], t_go: float, t_no: float, floor: float) -> tuple[dict, float]:
    cm = {e: {g: 0 for g in LABELS} for e in LABELS}
    hit = 0
    for r in rows:
        g = classify(r, t_go, t_no, floor)
        if g in LABELS:
            cm[r["expected"]][g] += 1
        hit += g == r["expected"]
    return cm, round(hit / len(rows), 3) if rows else 0.0


def false_go(cm: dict) -> int:
    """GO on an idea the humans marked NO-GO: the most expensive mistake, reported on its own."""
    return cm["NO-GO"]["GO"]


def table(cm: dict) -> str:
    out = "| expected \\ got | " + " | ".join(LABELS) + " |\n|---|" + "---|" * len(LABELS) + "\n"
    return out + "".join(f"| {e} | " + " | ".join(str(cm[e][g]) for g in LABELS) + " |\n" for e in LABELS)


def main(paths: list[str]) -> int:
    rows = [r for p in paths for r in json.loads(Path(p).read_text())["results"] if r.get("got") not in ("ERROR", None)]
    cfg = json.loads((ROOT / "config" / "verdict.json").read_text())
    cur = (cfg["t_go"], cfg["t_no"])
    grid = []
    for t_go in range(55, 90, 5):
        for t_no in range(30, t_go, 5):
            cm, acc = confusion(rows, t_go, t_no, cfg["floor"])
            grid.append((acc, -abs(t_go - cur[0]) - abs(t_no - cur[1]), t_go, t_no, cm))
    # fewest false GOs first, then accuracy, then the setting closest to the current one
    grid.sort(key=lambda g: (-false_go(g[4]), g[0], g[1]), reverse=True)
    cur_cm, cur_acc = confusion(rows, *cur, cfg["floor"])
    best = grid[0]
    md = [f"# Threshold tuning ({len(rows)} labelled runs from {len(paths)} eval file(s))\n",
          f"## Before: T_go={cur[0]}, T_no={cur[1]} → accuracy {cur_acc}, false GO on NO-GO ideas: {false_go(cur_cm)}\n",
          table(cur_cm),
          f"\n## After (best): T_go={best[2]}, T_no={best[3]} → accuracy {best[0]}, false GO on NO-GO ideas: {false_go(best[4])}\n",
          table(best[4]),
          "\n## All settings (top 10; fewest false GOs first, then accuracy)\n",
          "| T_go | T_no | accuracy | false GO |\n|---|---|---|---|\n"]
    md += [f"| {g[2]} | {g[3]} | {g[0]} | {false_go(g[4])} |\n" for g in grid[:10]]
    md.append(f"\nDecision: {'keep the current thresholds' if (best[0], -false_go(best[4])) <= (cur_acc, -false_go(cur_cm)) else f'move to T_go={best[2]}, T_no={best[3]} in config/verdict.json'}"
              f" (with only {len(rows)} labelled ideas, a change of one or two ideas is noise; re-check after more runs).\n")
    out = ROOT / "eval" / "results" / "threshold_tuning.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("".join(md))
    print("".join(md))
    print(f"saved {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
