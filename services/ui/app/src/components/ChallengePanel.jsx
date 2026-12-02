import { useState } from "react";
import { DIM_LABEL } from "../labels.js";

export default function ChallengePanel({ scores = [], evidence = [], onChallenge, busy, result }) {
  const [dimension, setDimension] = useState(scores[0]?.dimension || "competition");
  const [objection, setObjection] = useState("");
  const [evidenceId, setEvidenceId] = useState("");
  return (
    <section className="card" aria-label="challenge">
      <h3>Challenge a score</h3>
      <p className="muted">Give a specific objection or counter-evidence. Each accepted objection lowers that score by 0.5 (max 1.0) and its confidence by 0.1.</p>
      <form onSubmit={(e) => { e.preventDefault(); onChallenge({ dimension, objection, evidence_ids: evidenceId ? [evidenceId] : [] }); }}>
        <label>Dimension
          <select aria-label="dimension" value={dimension} onChange={(e) => setDimension(e.target.value)}>
            {scores.map((s) => <option key={s.dimension} value={s.dimension}>{DIM_LABEL[s.dimension] || s.dimension}</option>)}
          </select>
        </label>
        <label>Objection<textarea aria-label="objection" value={objection} onChange={(e) => setObjection(e.target.value)} required minLength={3} /></label>
        <label>Counter-evidence (optional)
          <select value={evidenceId} onChange={(e) => setEvidenceId(e.target.value)}>
            <option value="">none</option>
            {evidence.map((e) => <option key={e.evidence_id} value={e.evidence_id}>{e.name}</option>)}
          </select>
        </label>
        <button disabled={busy}>Submit challenge</button>
      </form>
      {result && <p className={result.accepted ? "ok" : "bad"} data-testid="challenge-result">
        {result.accepted ? (result.applied ? "Accepted: new version created." : "Accepted, but not applied.") : "Not accepted."} {result.reason}
      </p>}
    </section>
  );
}
