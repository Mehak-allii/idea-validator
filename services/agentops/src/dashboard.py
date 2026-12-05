"""Server-rendered HTML dashboard (no JavaScript, no external assets): metrics, recent runs, eval, drift."""
from __future__ import annotations

import html
from typing import Any, Optional

CSS = """body{font-family:system-ui,Segoe UI,sans-serif;margin:24px;color:#1f2933;background:#f7f8fa}
h1{font-size:22px}h2{font-size:16px;margin-top:28px}.cards{display:flex;gap:12px;flex-wrap:wrap}
.card{background:#fff;border:1px solid #e3e7ec;border-radius:8px;padding:12px 16px;min-width:130px}
.card b{display:block;font-size:22px}.card span{color:#61707f;font-size:12px}
table{border-collapse:collapse;background:#fff;border:1px solid #e3e7ec;font-size:13px}
th,td{padding:6px 10px;border-bottom:1px solid #eef1f4;text-align:left}th{background:#f1f4f7}
.bar{display:inline-block;height:10px;background:#4f6bed;border-radius:2px;vertical-align:middle}
.OK{color:#1a7f37}.WATCH{color:#9a6700}.DRIFT{color:#cf222e;font-weight:600}.muted{color:#61707f}
a{color:#4f6bed}"""


def esc(v: Any) -> str:
    return html.escape("" if v is None else str(v))


def card(label: str, value: Any) -> str:
    return f'<div class="card"><b>{esc(value)}</b><span>{esc(label)}</span></div>'


def table(head: list[str], rows: list[list[Any]], raw_cols: tuple[int, ...] = ()) -> str:
    th = "".join(f"<th>{esc(h)}</th>" for h in head)
    body = "".join("<tr>" + "".join(f"<td>{c if i in raw_cols else esc(c)}</td>" for i, c in enumerate(r)) + "</tr>"
                   for r in rows)
    return f"<table><tr>{th}</tr>{body or '<tr><td class=muted>no data yet</td></tr>'}</table>"


def bars(counts: dict[str, Any]) -> str:
    total = max([v for v in counts.values() if isinstance(v, (int, float))] or [1])
    rows = [[k, f'<span class="bar" style="width:{int(200 * v / total)}px"></span> {esc(v)}'] for k, v in counts.items()]
    return table(["", "count"], rows, raw_cols=(1,))


def render(m: dict, runs: list[dict], eval_report: Optional[dict], drift: dict, tools: Optional[dict] = None) -> str:
    tools = tools or {}
    lat = m.get("latency_ms", {})
    steps = sorted({k.rsplit("_", 1)[0] for k in lat if not k.startswith("total")})
    out = [f"<html><head><meta charset=utf-8><title>Idea Validator - AgentOps</title><style>{CSS}</style></head><body>",
           "<h1>Idea Validator · AgentOps dashboard</h1>",
           '<div class="cards">', card("runs", m["runs"]), card("p50 run time (ms)", lat.get("total_p50")),
           card("p95 run time (ms)", lat.get("total_p95")), card("tokens / run", m.get("tokens_per_run")),
           card("cost / run (USD)", m.get("cost_per_run_usd")), card("abstain rate", m.get("abstain_rate")),
           card("paused (budget)", m.get("paused_rate")), card("failed", m.get("failed_rate")),
           card("runs with fallback", m.get("fallback_runs")),
           card("blocked inputs (injection/harm)", m.get("status", {}).get("rejected", 0)),
           card("injections removed from pages", tools.get("injections_removed")),
           card("tool cache hit rate", tools.get("cache_hit_rate")), "</div>",
           "<h2>Verdicts</h2>", bars(m.get("verdicts", {})),
           "<h2>Run status</h2>", bars(m.get("status", {})),
           "<h2>Latency per step (ms)</h2>",
           table(["step", "p50", "p95"], [[s, lat.get(f"{s}_p50"), lat.get(f"{s}_p95")] for s in steps]),
           "<h2>Recent runs</h2>",
           table(["run", "kind", "status", "verdict", "score", "ms", "tokens", "fallbacks"],
                 [[f'<a href="/runs/{esc(r["run_id"])}/trace?view=html">{esc(r["run_id"][:8])}</a>', r["kind"], r["status"],
                   r["verdict"], r["score"], r["total_ms"], r["tokens"], r["fallbacks"]] for r in runs[:25]], raw_cols=(0,))]
    out.append("<h2>Latest evaluation</h2>")
    if eval_report:
        out.append(f'<p>{esc(eval_report.get("created"))} · {esc(eval_report.get("n"))} labelled ideas · accuracy '
                   f'<b>{esc(eval_report.get("accuracy"))}</b> · gate: <b class="{"OK" if eval_report.get("passed") else "DRIFT"}">'
                   f'{"PASS" if eval_report.get("passed") else "FAIL"}</b></p>')
        cm = eval_report.get("confusion", {})
        labels = eval_report.get("labels", [])
        out.append(table(["expected \\ got"] + labels, [[e] + [cm.get(e, {}).get(g, 0) for g in labels] for e in labels]))
    else:
        out.append("<p class=muted>No evaluation yet. Run the eval job.</p>")
    out.append(f'<h2>Drift <span class="{esc(drift["status"])}">{esc(drift["status"])}</span></h2>')
    out.append(f'<p class=muted>baseline {drift["baseline_runs"]} runs vs recent {drift["recent_runs"]} runs · '
               f'<a href="/drift">JSON</a></p>')
    out.append(table(["dimension", "mean base", "mean recent", "shift", "PSI", "status"],
                     [[d, v.get("mean_base"), v.get("mean_recent"), v.get("shift"), v.get("psi"),
                       f'<span class="{esc(v["status"])}">{esc(v["status"])}</span>'] for d, v in drift["dimensions"].items()],
                     raw_cols=(5,)))
    data = drift.get("data")
    if data:
        out.append(f'<h2>Knowledge base freshness</h2><p>{esc(data["cards"])} cards · {esc(data["cards_last_7_days"])} fetched in '
                   f'the last 7 days · newest fetch {esc(data["newest_fetch"])} · last ingestion '
                   f'{esc((data.get("last_ingestion") or {}).get("finished"))}</p>')
        out.append(table(["niche", "cards last 7 days", "older"],
                         [[n["niche"], n["recent_7d"], n["older"]] for n in data["niche_coverage"]]))
    out.append("</body></html>")
    return "".join(out)


def render_trace(run_id: str, events: list[dict], summary: dict) -> str:
    rows = [[e.get("seq"), e["step"], e["status"], e.get("ms"), (e.get("spend") or {}).get("tokens"),
             (e.get("spend") or {}).get("cost_usd"), str(e.get("detail"))[:160]] for e in events]
    return (f"<html><head><meta charset=utf-8><title>Trace {esc(run_id)}</title><style>{CSS}</style></head><body>"
            f'<h1>Trace {esc(run_id)}</h1><div class="cards">{card("status", summary["status"])}{card("verdict", summary["verdict"])}'
            f'{card("total ms", summary["total_ms"])}{card("tokens", summary["tokens"])}{card("cost USD", summary["cost_usd"])}</div>'
            "<h2>Time per step</h2>" + bars(summary["steps"]) +
            "<h2>Events</h2>" + table(["#", "step", "status", "ms", "tokens so far", "cost so far", "detail"], rows) +
            '<p><a href="/dashboard">← dashboard</a></p></body></html>')
