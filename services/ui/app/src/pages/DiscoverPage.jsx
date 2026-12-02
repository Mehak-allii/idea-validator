import { useState } from "react";
import { api } from "../api.js";
import RunView from "./RunView.jsx";

export function DiscoverResults({ result, onValidate }) {
  return (
    <div>
      <section className="card"><h3>Suggested ideas</h3>
        {result.kept.length === 0 && <p className="muted">No idea survived the debate. Try another niche.</p>}
        {result.kept.map((k, i) => {
          const platforms = new Set((k.evidence || []).map((e) => e.source));
          return (
            <article key={i} className="idea">
              <h4>{k.idea.title} <span className="badge niche">{k.idea.niche}</span></h4>
              <p><b>Problem:</b> {k.idea.problem}</p>
              <p><b>For:</b> {k.idea.customer} · <b>Solution:</b> {k.idea.solution}</p>
              <p className="muted">{(k.evidence || []).length} evidence cards on {platforms.size} platform(s) · debate rounds: {k.rounds}</p>
              {k.objections?.length > 0 && <p className="muted">Skeptic: {k.objections.map((o) => o.text).join(" | ")}</p>}
              <button onClick={() => onValidate(k.idea)}>Validate this idea</button>
            </article>
          );
        })}
      </section>
      {result.dropped.length > 0 && (
        <section className="card"><h3>Dropped by the debate</h3>
          <ul>{result.dropped.map((d, i) => <li key={i}><b>{d.idea.title}</b>: {d.reason}</li>)}</ul>
        </section>
      )}
    </div>
  );
}

export default function DiscoverPage({ onValidate }) {
  const [runId, setRunId] = useState(null);
  const [n, setN] = useState(4);
  const [error, setError] = useState("");
  async function start() {
    setError("");
    try { setRunId((await api("/discover", { method: "POST", body: { n } })).run_id); } catch (e) { setError(e.message); }
  }
  return (
    <div>
      <section className="card">
        <h2>Discover ideas that fit you</h2>
        <p className="muted">Idea agents look at niche gaps in the knowledge base, propose ideas, and a skeptic attacks them with evidence (max 3 rounds).</p>
        <label className="inline">How many ideas<input type="number" min="1" max="8" value={n} onChange={(e) => setN(Number(e.target.value))} /></label>
        <button onClick={start}>Discover</button>
        {error && <p className="bad">{error}</p>}
      </section>
      {runId && <RunView key={runId} runId={runId} onNewRun={setRunId}>{(run) => <DiscoverResults result={run.discover} onValidate={onValidate} />}</RunView>}
    </div>
  );
}
