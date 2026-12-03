import { DIM_LABEL } from "../labels.js";

const COLORS = { GO: "go", PIVOT: "pivot", "NO-GO": "nogo", INSUFFICIENT_EVIDENCE: "insufficient" };

export default function VerdictCard({ verdict, evidence = [] }) {
  if (!verdict) return null;
  const ev = Object.fromEntries(evidence.map((e) => [e.evidence_id, e]));
  const label = verdict.verdict === "INSUFFICIENT_EVIDENCE" ? "INSUFFICIENT EVIDENCE" : verdict.verdict;
  return (
    <section className="card verdict" aria-label="verdict card">
      <header className="verdict-head">
        <span className={`badge ${COLORS[verdict.verdict]}`} data-testid="verdict-badge">{label}</span>
        {verdict.stability === "BORDERLINE" && <span className="badge borderline">BORDERLINE</span>}
        <div className="numbers">
          {verdict.score != null && <span>Score <b>{verdict.score.toFixed(1)}</b>/100</span>}
          <span>Confidence <b>{Math.round(verdict.confidence * 100)}%</b></span>
          <span className="muted">v{verdict.version} · {verdict.versions?.engine} · rubrics {verdict.versions?.rubrics}</span>
        </div>
      </header>
      {verdict.reason && <p className="reason" data-testid="verdict-reason">{verdict.reason}</p>}

      <div className="gates">
        {Object.entries(verdict.gates || {}).map(([g, s]) => (
          <span key={g} className={`gate ${s}`}>{g}: {s}</span>
        ))}
      </div>

      <table className="dims">
        <thead><tr><th>Dimension</th><th>Score</th><th>Conf.</th><th>Weight</th><th>Why (evidence)</th></tr></thead>
        <tbody>
          {(verdict.scores || []).map((s) => (
            <tr key={s.dimension} className={verdict.weakest_dimension === s.dimension ? "weakest" : ""}>
              <td>{DIM_LABEL[s.dimension] || s.dimension}{verdict.weakest_dimension === s.dimension && <small> (weakest)</small>}</td>
              <td>{s.evidence_ids.length ? s.score.toFixed(1) : <i>abstained</i>}</td>
              <td>{Math.round(s.confidence * 100)}%</td>
              <td>{verdict.weights?.[s.dimension] != null ? Math.round(verdict.weights[s.dimension]) : "–"}</td>
              <td>
                <div>{s.reason}</div>
                <div className="cites">
                  {s.evidence_ids.map((id) => (
                    <a key={id} href={ev[id]?.url || "#"} target="_blank" rel="noreferrer" title={ev[id]?.quote}>
                      [{ev[id]?.name || id}]
                    </a>
                  ))}
                </div>
              </td>
            </tr>
          ))}
        </tbody>
      </table>

      {verdict.what_would_make_go?.length > 0 && (
        <div className="whatgo">
          <h4>What would make it a stable GO</h4>
          <ul>
            {verdict.what_would_make_go.map((w, i) => (
              <li key={i}>{DIM_LABEL[w.dimension] || w.dimension}: {w.from_score} → {w.to_score} ⇒ {w.new_verdict} ({w.new_score.toFixed(1)})</li>
            ))}
          </ul>
        </div>
      )}
      {verdict.sensitivity?.flipped > 0 && (
        <div className="sens" data-testid="sensitivity">
          <h4>Sensitivity: the verdict flips when</h4>
          <ul>{verdict.sensitivity.flips.map((f, i) => <li key={i}>{f.change} → {f.verdict}{f.score != null ? ` (${f.score.toFixed(1)})` : ""}</li>)}</ul>
        </div>
      )}
    </section>
  );
}
