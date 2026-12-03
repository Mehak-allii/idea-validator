import { STEP_LABEL } from "../labels.js";

export default function LiveProgress({ events = [], budget }) {
  const last = events.length ? events[events.length - 1].spend : budget?.spent;
  const byStep = [];
  for (const e of events) {
    const prev = byStep.find((s) => s.step === e.step);
    if (prev) Object.assign(prev, { status: e.status, ms: e.ms ?? prev.ms, detail: e.detail ?? prev.detail });
    else byStep.push({ ...e });
  }
  return (
    <section className="card progress" aria-label="live progress">
      <h3>Agents at work</h3>
      <ol>
        {byStep.map((s) => (
          <li key={s.step} className={`step ${s.status}`}>
            <span className="dot" />
            <span>{STEP_LABEL[s.step] || s.step}</span>
            <span className="muted">{s.status}{s.ms != null ? ` · ${(s.ms / 1000).toFixed(1)}s` : ""}</span>
            {s.detail && typeof s.detail === "object" && s.step !== "run" && (
              <code className="detail">{Object.entries(s.detail).slice(0, 4).map(([k, v]) => `${k}: ${typeof v === "object" ? JSON.stringify(v) : v}`).join(" · ")}</code>
            )}
          </li>
        ))}
      </ol>
      {last && (
        <div className="spend" data-testid="spend">
          Spend: {last.tokens} tokens · {last.pages} searches · {last.steps} steps · ${Number(last.cost_usd).toFixed(4)}
          {budget && <span className="muted"> (limits {budget.max_tokens} tokens · ${budget.max_cost_usd})</span>}
        </div>
      )}
    </section>
  );
}
