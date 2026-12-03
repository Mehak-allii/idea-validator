import { useEffect, useState } from "react";
import { api } from "../api.js";
import { DIM_LABEL } from "../labels.js";

export default function HistoryPage({ onOpen }) {
  const [runs, setRuns] = useState([]);
  const [pick, setPick] = useState([]);
  const [cmp, setCmp] = useState(null);
  useEffect(() => { api("/history?kind=validate").then((r) => setRuns(r.runs)).catch(() => {}); }, []);
  const toggle = (id) => setPick((p) => (p.includes(id) ? p.filter((x) => x !== id) : [...p, id].slice(-2)));
  async function compare() { setCmp(await api(`/compare?a=${pick[0]}&b=${pick[1]}`)); }
  return (
    <div>
      <section className="card"><h2>History</h2>
        <table className="dims"><thead><tr><th /><th>Idea</th><th>Version</th><th>Verdict</th><th>Score</th><th>When</th><th /></tr></thead>
          <tbody>{runs.map((r) => (
            <tr key={r.run_id}>
              <td><input type="checkbox" aria-label={`pick ${r.run_id}`} checked={pick.includes(r.run_id)} onChange={() => toggle(r.run_id)} /></td>
              <td>{r.title}</td><td>v{r.version}</td><td>{r.verdict || r.status}</td>
              <td>{r.score != null ? r.score.toFixed(1) : "–"}</td><td className="muted">{new Date(r.created_at).toLocaleString()}</td>
              <td><button className="link" onClick={() => onOpen(r.run_id)}>open</button></td>
            </tr>))}
          </tbody></table>
        <button disabled={pick.length !== 2} onClick={compare}>Compare selected (2)</button>
      </section>
      {cmp && (
        <section className="card" aria-label="comparison"><h3>{cmp.a.title} v{cmp.a.version} vs {cmp.b.title} v{cmp.b.version}</h3>
          <p>{cmp.a.verdict} ({cmp.a.score?.toFixed(1)}) → {cmp.b.verdict} ({cmp.b.score?.toFixed(1)})</p>
          <table className="dims"><thead><tr><th>Dimension</th><th>A</th><th>B</th><th>Δ</th></tr></thead>
            <tbody>{cmp.dimensions.map((d) => (
              <tr key={d.dimension}><td>{DIM_LABEL[d.dimension] || d.dimension}</td><td>{d.a}</td><td>{d.b}</td>
                <td className={d.delta > 0 ? "ok" : d.delta < 0 ? "bad" : ""}>{d.delta > 0 ? "+" : ""}{d.delta}</td></tr>))}
            </tbody></table>
        </section>
      )}
    </div>
  );
}
