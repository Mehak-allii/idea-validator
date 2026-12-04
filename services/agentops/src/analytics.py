"""Pure functions over trace events: run summaries, metrics, drift. Unit-tested without a database."""
from __future__ import annotations

import math
from collections import Counter, defaultdict
from statistics import mean
from typing import Any, Iterable

DIMENSIONS = ["demand_pain", "competition", "differentiation", "feasibility", "risk", "learning"]
BINS = [0, 1, 2, 3, 4, 5.01]


def pct(values: list[float], p: float) -> float | None:
    if not values:
        return None
    v = sorted(values)
    k = (len(v) - 1) * p
    lo, hi = math.floor(k), math.ceil(k)
    return round(v[lo] + (v[hi] - v[lo]) * (k - lo), 1)


def by_run(events: Iterable[dict]) -> dict[str, list[dict]]:
    runs: dict[str, list[dict]] = defaultdict(list)
    for e in events:
        runs[e["run_id"]].append(e)
    for evs in runs.values():
        evs.sort(key=lambda e: e.get("seq", 0))
    return runs


def run_summary(events: list[dict]) -> dict[str, Any]:
    """One row per run: status, verdict, time per step, spend, fallbacks, abstained dimensions, dimension scores."""
    s: dict[str, Any] = {"run_id": events[0]["run_id"], "kind": events[0].get("kind"), "status": "running",
                         "started": events[0].get("ts"), "steps": {}, "verdict": None, "score": None, "fallbacks": 0,
                         "abstained": [], "scores": {}, "paused": False, "failed_step": None,
                         "tokens": 0, "cost_usd": 0.0, "pages": 0}
    for e in events:
        if e["status"] in ("done", "failed") and e.get("ms") is not None and e["step"] != "run":
            s["steps"][e["step"]] = e["ms"]
        d = e.get("detail") or {}
        if e["status"] == "paused":
            s["paused"] = True
        if e["status"] == "failed":
            s["status"], s["failed_step"] = "failed", e["step"]
        if e["step"] in ("score", "rescore") and e["status"] == "done" and isinstance(d, dict):
            s["fallbacks"] += int(d.get("fallbacks", 0) or 0)
            s["abstained"] = d.get("abstained", s["abstained"])
            s["scores"].update(d.get("scores") or {})
        if e["step"] == "verdict" and e["status"] == "done" and isinstance(d, dict):
            s["verdict"], s["score"] = d.get("verdict"), d.get("score")
        if e["step"] == "input_check" and e["status"] == "done" and isinstance(d, dict) and d.get("ok") is False:
            s["status"] = "rejected"
        if e["step"] == "run" and e["status"] == "done":
            s["status"] = "done"
        sp = e.get("spend")
        if sp:  # cumulative spend: keep the latest value seen
            s["tokens"], s["cost_usd"], s["pages"] = sp.get("tokens", 0), sp.get("cost_usd", 0.0), sp.get("pages", 0)
    s["total_ms"] = sum(s["steps"].values())
    return s


def metrics(events: Iterable[dict]) -> dict[str, Any]:
    rows = [run_summary(evs) for evs in by_run(events).values()]
    step_ms: dict[str, list[float]] = defaultdict(list)
    for r in rows:
        for step, ms in r["steps"].items():
            step_ms[step].append(ms)
    scored = [r for r in rows if r["scores"]]
    n = len(rows) or 1
    return {
        "runs": len(rows),
        "status": dict(Counter(r["status"] for r in rows)),
        "verdicts": dict(Counter(r["verdict"] for r in rows if r["verdict"])),
        "paused_rate": round(sum(r["paused"] for r in rows) / n, 3),
        "failed_rate": round(sum(r["status"] == "failed" for r in rows) / n, 3),
        "fallback_runs": sum(r["fallbacks"] > 0 for r in rows),
        "abstain_rate": round(sum(len(r["abstained"]) for r in scored) / (6 * len(scored)), 3) if scored else None,
        "tokens_per_run": round(mean(r["tokens"] for r in rows), 1) if rows else None,
        "cost_per_run_usd": round(mean(r["cost_usd"] for r in rows), 5) if rows else None,
        "latency_ms": {"total_p50": pct([r["total_ms"] for r in rows if r["total_ms"]], 0.5),
                       "total_p95": pct([r["total_ms"] for r in rows if r["total_ms"]], 0.95),
                       **{f"{k}_p50": pct(v, 0.5) for k, v in sorted(step_ms.items())},
                       **{f"{k}_p95": pct(v, 0.95) for k, v in sorted(step_ms.items())}},
        "failed_steps": dict(Counter(r["failed_step"] for r in rows if r["failed_step"])),
    }


def _hist(values: list[float]) -> list[float]:
    counts = [0] * (len(BINS) - 1)
    for v in values:
        for i in range(len(BINS) - 1):
            if BINS[i] <= v < BINS[i + 1]:
                counts[i] += 1
                break
    total = sum(counts) or 1
    return [max(c / total, 1e-4) for c in counts]   # floor avoids log(0)


def psi(base: list[float], recent: list[float]) -> float:
    """Population stability index over score bins 0-1,1-2,...,4-5 (0.1 = watch, 0.25 = drift)."""
    b, r = _hist(base), _hist(recent)
    return round(sum((ri - bi) * math.log(ri / bi) for bi, ri in zip(b, r)), 3)


def drift(baseline: list[dict], recent: list[dict], psi_watch: float = 0.1, psi_drift: float = 0.25,
          mean_drift: float = 0.75) -> dict[str, Any]:
    """Compare run summaries of two windows: per-dimension scores, verdict mix, abstain and fallback rates."""
    dims = {}
    status = "OK"
    for d in DIMENSIONS:
        b = [r["scores"][d] for r in baseline if d in r["scores"]]
        r_ = [r["scores"][d] for r in recent if d in r["scores"]]
        if len(b) < 3 or len(r_) < 3:
            dims[d] = {"n_base": len(b), "n_recent": len(r_), "status": "NOT_ENOUGH_DATA"}
            continue
        p, shift = psi(b, r_), round(mean(r_) - mean(b), 2)
        st = "DRIFT" if p >= psi_drift or abs(shift) >= mean_drift else "WATCH" if p >= psi_watch else "OK"
        dims[d] = {"n_base": len(b), "n_recent": len(r_), "mean_base": round(mean(b), 2), "mean_recent": round(mean(r_), 2),
                   "shift": shift, "psi": p, "status": st}
        if st == "DRIFT" or (st == "WATCH" and status == "OK"):
            status = st

    def rate(rows: list[dict], key: str) -> float | None:
        scored = [r for r in rows if r["scores"]]
        if not scored:
            return None
        if key == "abstain":
            return round(sum(len(r["abstained"]) for r in scored) / (6 * len(scored)), 3)
        return round(sum(r["fallbacks"] > 0 for r in scored) / len(scored), 3)

    def mix(rows: list[dict]) -> dict[str, float]:
        c = Counter(r["verdict"] for r in rows if r["verdict"])
        t = sum(c.values()) or 1
        return {k: round(v / t, 2) for k, v in sorted(c.items())}

    return {"status": status, "baseline_runs": len(baseline), "recent_runs": len(recent), "dimensions": dims,
            "verdict_mix": {"baseline": mix(baseline), "recent": mix(recent)},
            "abstain_rate": {"baseline": rate(baseline, "abstain"), "recent": rate(recent, "abstain")},
            "fallback_rate": {"baseline": rate(baseline, "fallback"), "recent": rate(recent, "fallback")},
            "thresholds": {"psi_watch": psi_watch, "psi_drift": psi_drift, "mean_shift": mean_drift}}
