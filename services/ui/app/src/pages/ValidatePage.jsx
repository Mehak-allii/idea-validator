import { useState } from "react";
import { api } from "../api.js";

export default function ValidatePage({ initial, onStarted }) {
  const [idea, setIdea] = useState(initial || { title: "", problem: "", customer: "", solution: "" });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const set = (k) => (e) => setIdea({ ...idea, [k]: e.target.value });
  async function submit(e) {
    e.preventDefault();
    setBusy(true); setError("");
    try {
      const r = await api("/validate", { method: "POST", body: { idea } });
      onStarted(r.run_id, r.cached);
    } catch (err) { setError(err.message); } finally { setBusy(false); }
  }
  return (
    <form className="card" onSubmit={submit} aria-label="validate form">
      <h2>Validate an idea</h2>
      <label>Title<input value={idea.title} onChange={set("title")} required placeholder="PayNudge" /></label>
      <label>Problem<textarea value={idea.problem} onChange={set("problem")} placeholder="Student freelancers forget to chase unpaid invoices" /></label>
      <label>Customer<input value={idea.customer} onChange={set("customer")} placeholder="student freelancers in Pakistan" /></label>
      <label>Solution<textarea value={idea.solution} onChange={set("solution")} placeholder="Automatic polite payment reminders over WhatsApp" /></label>
      {error && <p className="bad">{error}</p>}
      <button disabled={busy}>{busy ? "Starting…" : "Validate"}</button>
    </form>
  );
}
