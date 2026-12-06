"""Verdict tuning: replay the recorded verdict inputs of each labelled run through the real M11 engine with
different settings (T_go, T_no, floor, evidence gate, effort slack) and compare with the human labels.

  python eval/agent/tune_thresholds.py eval/results/agent_eval_*.json

Runs that have a recorded `verdict_request` are replayed exactly (gates included). Older runs without it fall
back to re-classifying the score with T_go/T_no only. Writes eval/results/threshold_tuning.md with the before
and after confusion matrices. Ranking: fewest false GOs (GO on a human NO-GO), then accuracy, then the
setting closest to the current config, so we never move values for nothing.
"""
from __future__ import annotations

import itertools
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "services" / "verdict"))
LABELS = ["GO", "PIVOT", "NO-GO", "INSUFFICIENT_EVIDENCE"]
FIRST_FIVE = ["demand_pain", "competition", "differentiation", "feasibility", "risk"]
GRID: dict[str, list[float]] = {"t_go": [60, 65, 70, 75], "t_no": [40, 45, 50, 55], "min_sources": [3], "min_platforms": [2],
        "effort_slack": [1.0, 1.25, 1.5]}


def classify(row: dict, t_go: float, t_no: float, floor: float) -> str:
    """Score-only fallback for runs without a recorded verdict request."""
    if row.get("score") is None or row["got"] not in ("GO", "PIVOT", "NO-GO"):
        return row["got"]
    if row["score"] < t_no:
        return "NO-GO"
    breach = any(row.get("dims", {}).get(d, 5) < floor for d in FIRST_FIVE)
    return "GO" if row["score"] >= t_go and not breach else "PIVOT"


def make_replayer():
    try:
        from src.engine import decide
        from src.models import EngineConfig, VerdictRequest
    except ImportError:
        return None

    def replay(row: dict, settings: dict, base_cfg: dict) -> str:
        cfg = EngineConfig(**{**base_cfg, **settings})
        return decide(VerdictRequest(**row["verdict_request"]), cfg).verdict
    return replay


def confusion(rows: list[dict], settings: dict, base_cfg: dict, replay) -> tuple[dict, float]:
    cm = {e: {g: 0 for g in LABELS} for e in LABELS}
    hit = 0
    for r in rows:
        if replay and r.get("verdict_request"):
            g = replay(r, settings, base_cfg)
        else:
            g = classify(r, settings.get("t_go", base_cfg["t_go"]), settings.get("t_no", base_cfg["t_no"]), base_cfg["floor"])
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


def fmt(s: dict) -> str:
    return ", ".join(f"{k}={v}" for k, v in s.items())


def main(paths: list[str]) -> int:
    rows = [r for p in paths for r in json.loads(Path(p).read_text())["results"] if r.get("got") not in ("ERROR", None)]
    base_cfg = json.loads((ROOT / "config" / "verdict.json").read_text())
    replay = make_replayer()
    exact = sum(1 for r in rows if r.get("verdict_request")) if replay else 0
    keys = list(GRID)
    current = {k: base_cfg.get(k, {"min_sources": 3, "min_platforms": 2, "effort_slack": 1.0}.get(k)) for k in keys}
    grid = []
    for combo in itertools.product(*GRID.values()):
        s = dict(zip(keys, combo))
        if s["t_no"] >= s["t_go"]:
            continue
        cm, acc = confusion(rows, s, base_cfg, replay)
        dist = sum(abs(float(s[k]) - float(current[k])) / ((max(GRID[k]) - min(GRID[k])) or 1) for k in keys)
        grid.append((false_go(cm), -acc, dist, s, cm, acc))
    grid.sort(key=lambda g: (g[0], g[1], g[2]))
    cur_cm, cur_acc = confusion(rows, current, base_cfg, replay)
    best = grid[0]
    better = (best[0], -best[5]) < (false_go(cur_cm), -cur_acc)
    md = [f"# Verdict tuning ({len(rows)} labelled runs, {exact} replayed exactly through M11, {len(paths)} eval file(s))\n\n",
          f"## Before: {fmt(current)} → accuracy {cur_acc}, false GO on NO-GO ideas: {false_go(cur_cm)}\n\n", table(cur_cm),
          f"\n## After (best): {fmt(best[3])} → accuracy {best[5]}, false GO on NO-GO ideas: {best[0]}\n\n", table(best[4]),
          "\n## Top 10 settings (fewest false GOs, then accuracy, then closest to current)\n\n",
          "| " + " | ".join(keys) + " | accuracy | false GO |\n|" + "---|" * (len(keys) + 2) + "\n"]
    md += ["| " + " | ".join(str(g[3][k]) for k in keys) + f" | {g[5]} | {g[0]} |\n" for g in grid[:10]]
    changes = {k: best[3][k] for k in keys if best[3][k] != current[k]}
    md.append("\nDecision: " + (f"apply {fmt(changes)} in config/verdict.json" if better and changes else "keep the current settings")
              + f". With {len(rows)} labelled ideas each idea is {round(100 / max(len(rows), 1))}% of accuracy, so only clear gains"
              " are applied, and the values are re-checked on the next evaluation.\n")
    out = ROOT / "eval" / "results" / "threshold_tuning.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("".join(md))
    print("".join(md))
    print(f"saved {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
