import { useCallback, useEffect, useRef, useState } from "react";
import { api, streamRun } from "../api.js";
import ApprovalPrompt from "../components/ApprovalPrompt.jsx";
import ChallengePanel from "../components/ChallengePanel.jsx";
import ClarifyForm from "../components/ClarifyForm.jsx";
import LiveProgress from "../components/LiveProgress.jsx";
import VerdictCard from "../components/VerdictCard.jsx";
import WhatIfPanel from "../components/WhatIfPanel.jsx";

export default function RunView({ runId, onNewRun, children }) {
  const [run, setRun] = useState(null);
  const [events, setEvents] = useState([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [challengeResult, setChallengeResult] = useState(null);
  const closer = useRef(null);

  const load = useCallback(async () => {
    const r = await api(`/runs/${runId}`);
    setRun(r);
    setEvents(r.trace || []);
    return r;
  }, [runId]);

  const follow = useCallback(async () => {
    const r = await load();
    if (["done", "failed", "rejected", "awaiting_approval", "needs_clarification"].includes(r.status)) return;
    const after = (r.trace || []).length - 1;
    closer.current = streamRun(runId, after, (ev) => setEvents((prev) => [...prev, ev]), () => load());
  }, [runId, load]);

  useEffect(() => {
    setChallengeResult(null);
    follow().catch((e) => setError(e.message));
    return () => closer.current && closer.current();
  }, [follow]);

  async function act(fn) {
    setBusy(true); setError("");
    try { await fn(); } catch (e) { setError(e.message); } finally { setBusy(false); }
  }

  if (!run) return <p className="muted">Loading run…</p>;
  return (
    <div className="runview">
      <div className="run-head">
        <h2>{run.kind === "discover" ? "Discover" : run.idea?.title} <small className="muted">v{run.version} · {run.status}</small></h2>
        {run.parent_run_id && <button className="link" onClick={() => onNewRun(run.parent_run_id)}>← previous version</button>}
      </div>
      {error && <p className="bad">{error}</p>}
      <LiveProgress events={events} budget={run.budget} />
      {run.status === "awaiting_approval" && (
        <ApprovalPrompt approval={run.approval} busy={busy}
          onApprove={() => act(async () => { await api(`/runs/${runId}/approve`, { method: "POST" }); await follow(); })} />
      )}
      {run.status === "needs_clarification" && (
        <ClarifyForm questions={run.questions} busy={busy}
          onSubmit={(answers) => act(async () => { await api(`/runs/${runId}/answers`, { method: "POST", body: { answers } }); await follow(); })} />
      )}
      {run.status === "rejected" && <section className="card bad"><h3>Input rejected</h3><ul>{(run.rejection || []).map((r) => <li key={r}>{r}</li>)}</ul></section>}
      {run.status === "failed" && <section className="card bad"><h3>Run failed</h3><p>{run.error}</p></section>}
      {run.status === "done" && run.kind === "validate" && (
        <>
          <VerdictCard verdict={run.verdict} evidence={run.evidence} />
          {run.whatif && <p className="muted">What-if changes: {JSON.stringify(run.whatif)}</p>}
          <div className="grid2">
            <WhatIfPanel profile={run.profile} busy={busy}
              onRun={(profile) => act(async () => { const r = await api(`/runs/${runId}/whatif`, { method: "POST", body: { profile } }); onNewRun(r.run_id); })} />
            <ChallengePanel scores={run.verdict?.scores} evidence={run.evidence} busy={busy} result={challengeResult}
              onChallenge={(body) => act(async () => {
                const r = await api(`/runs/${runId}/challenge`, { method: "POST", body });
                setChallengeResult(r);
                if (r.applied) onNewRun(r.run_id);
              })} />
          </div>
          <details className="card"><summary>Evidence ({run.evidence?.length || 0} cards)</summary>
            <ul className="evidence">{(run.evidence || []).map((e) => (
              <li key={e.evidence_id}><a href={e.url} target="_blank" rel="noreferrer">{e.name}</a> <span className="muted">({e.source}, {e.published_at})</span> — {e.quote.slice(0, 160)}</li>
            ))}</ul>
          </details>
        </>
      )}
      {run.status === "done" && run.kind === "discover" && children && children(run)}
    </div>
  );
}
