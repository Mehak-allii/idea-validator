import { useState } from "react";
import { api, setToken } from "../api.js";

export default function Login({ onLogin }) {
  const [mode, setMode] = useState("login");
  const [form, setForm] = useState({ username: "", password: "" });
  const [error, setError] = useState("");
  async function submit(e) {
    e.preventDefault();
    setError("");
    try {
      const r = await api(`/auth/${mode}`, { method: "POST", body: form });
      setToken(r.token);
      onLogin(r.user);
    } catch (err) { setError(err.message); }
  }
  return (
    <div className="center">
      <form className="card login" onSubmit={submit}>
        <h1>Idea Validator</h1>
        <p className="muted">Find and validate a project idea with evidence: GO, PIVOT, NO-GO or INSUFFICIENT EVIDENCE.</p>
        <label>Username<input value={form.username} onChange={(e) => setForm({ ...form, username: e.target.value })} required /></label>
        <label>Password<input type="password" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} required /></label>
        {error && <p className="bad">{error}</p>}
        <button>{mode === "login" ? "Log in" : "Create account"}</button>
        <button type="button" className="link" onClick={() => setMode(mode === "login" ? "signup" : "login")}>
          {mode === "login" ? "No account? Sign up" : "Have an account? Log in"}
        </button>
      </form>
    </div>
  );
}
