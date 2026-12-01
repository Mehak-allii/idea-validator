"""Niche trends and gaps from monthly card counts (pure functions, unit-tested)."""
from __future__ import annotations

from datetime import date, timedelta


def last_months(n: int = 12, today: date | None = None) -> list[str]:
    d = (today or date.today()).replace(day=1)
    out = []
    for _ in range(n):
        out.append(d.isoformat()[:7])
        d = (d - timedelta(days=1)).replace(day=1)
    return list(reversed(out))


def label(series: list[int], total: int, saturated_at: int) -> str:
    recent, before = sum(series[-3:]), sum(series[-6:-3])
    ratio = (recent + 1) / (before + 1)
    if ratio >= 1.25 and recent >= 3:
        return "rising"
    if total >= saturated_at and ratio < 1.1:
        return "saturated"
    return "flat"


def build_niches(rows: list[tuple[str, str, int]], months: list[str], by_source: dict[str, dict[str, int]]) -> list[dict]:
    """rows: (niche, 'YYYY-MM', count). by_source: niche -> {source: count} over all time."""
    series: dict[str, dict[str, int]] = {}
    for niche, month, n in rows:
        series.setdefault(niche, {})[month] = int(n)
    totals = {k: sum(v.values()) for k, v in by_source.items()} if by_source else {}
    ordered = sorted(totals.values())
    saturated_at = ordered[int(len(ordered) * 0.75)] if ordered else 10**9
    out = []
    for niche in sorted(set(series) | set(by_source)):
        s = [series.get(niche, {}).get(m, 0) for m in months]
        out.append({"niche": niche, "monthly": dict(zip(months, s)), "last_12m": sum(s), "total": totals.get(niche, sum(s)),
                    "by_source": by_source.get(niche, {}), "trend": label(s, totals.get(niche, sum(s)), saturated_at)})
    return sorted(out, key=lambda n: -n["total"])


def gaps(niches: list[dict], top: int = 8) -> list[dict]:
    """Demand (HN discussion) relative to supply (GitHub repos + Product Hunt launches), boosted if rising."""
    out = []
    for n in niches:
        if n["niche"] == "general":
            continue
        src = n["by_source"]
        demand, supply = src.get("hackernews", 0), src.get("github", 0) + src.get("producthunt", 0)
        score = (demand + 1) / (supply + 1) * (1.3 if n["trend"] == "rising" else 0.8 if n["trend"] == "saturated" else 1.0)
        out.append({"niche": n["niche"], "gap_score": round(score, 2), "demand": demand, "supply": supply, "trend": n["trend"]})
    return sorted(out, key=lambda g: -g["gap_score"])[:top]
