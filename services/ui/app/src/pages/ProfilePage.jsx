import { useState } from "react";
import { api } from "../api.js";

export default function ProfilePage({ profile, onSaved }) {
  const [p, setP] = useState({ goal: "portfolio", hours_per_week: 10, weeks_available: 12, team_size: 2, compute: "laptop",
    ...(profile || {}), skills: (profile?.skills || []).join(", "), interests: (profile?.interests || []).join(", ") });
  const [msg, setMsg] = useState("");
  const set = (k, num) => (e) => setP({ ...p, [k]: num ? Number(e.target.value) : e.target.value });
  async function save(e) {
    e.preventDefault();
    const body = { ...p, skills: p.skills.split(",").map((s) => s.trim()).filter(Boolean),
      interests: p.interests.split(",").map((s) => s.trim()).filter(Boolean) };
    delete body.version;
    const r = await api("/profile", { method: "PUT", body });
    setMsg(`Saved as profile version ${r.version}.`);
    onSaved(r);
  }
  return (
    <form className="card" onSubmit={save} aria-label="profile form">
      <h2>Your profile</h2>
      <p className="muted">Used to judge feasibility and to pick weights. Every change makes a new profile version.</p>
      <div className="row">
        <label>Goal<select value={p.goal} onChange={set("goal")}>
          <option value="portfolio">Portfolio</option><option value="startup">Startup</option><option value="course_project">Course project</option></select></label>
        <label>Hours per week<input type="number" min="1" max="80" value={p.hours_per_week} onChange={set("hours_per_week", true)} /></label>
        <label>Weeks available<input type="number" min="1" max="52" value={p.weeks_available} onChange={set("weeks_available", true)} /></label>
        <label>Team size<input type="number" min="1" max="10" value={p.team_size} onChange={set("team_size", true)} /></label>
      </div>
      <label>Skills (comma separated)<input value={p.skills} onChange={set("skills")} placeholder="python, react, sql" /></label>
      <label>Interests (comma separated)<input value={p.interests} onChange={set("interests")} placeholder="education, fintech" /></label>
      <label>Compute<select value={p.compute} onChange={set("compute")}><option value="laptop">Laptop</option><option value="gpu">GPU available</option></select></label>
      <button>Save profile</button>
      {msg && <p className="ok">{msg}</p>}
    </form>
  );
}
