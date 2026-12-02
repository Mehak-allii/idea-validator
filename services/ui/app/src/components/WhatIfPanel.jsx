import { useState } from "react";

export default function WhatIfPanel({ profile, onRun, busy }) {
  const [p, setP] = useState({ hours_per_week: profile?.hours_per_week ?? 10, weeks_available: profile?.weeks_available ?? 12,
    team_size: profile?.team_size ?? 1, goal: profile?.goal ?? "portfolio" });
  const num = (k) => (e) => setP({ ...p, [k]: Number(e.target.value) });
  return (
    <section className="card" aria-label="what-if">
      <h3>What if…</h3>
      <p className="muted">Change your situation; only the affected scores are re-run, and a new version is saved.</p>
      <form className="row" onSubmit={(e) => { e.preventDefault(); onRun(p); }}>
        <label>Hours/week<input type="number" min="1" max="80" value={p.hours_per_week} onChange={num("hours_per_week")} /></label>
        <label>Weeks<input type="number" min="1" max="52" value={p.weeks_available} onChange={num("weeks_available")} /></label>
        <label>Team size<input type="number" min="1" max="10" value={p.team_size} onChange={num("team_size")} /></label>
        <label>Goal
          <select value={p.goal} onChange={(e) => setP({ ...p, goal: e.target.value })}>
            <option value="portfolio">Portfolio</option><option value="startup">Startup</option><option value="course_project">Course project</option>
          </select>
        </label>
        <button disabled={busy}>Run what-if</button>
      </form>
    </section>
  );
}
