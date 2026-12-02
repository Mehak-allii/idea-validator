// All calls go to the gateway. The API address comes from /config.js at runtime (never baked in).
const base = () => (window.APP_CONFIG && window.APP_CONFIG.API_BASE) || "/api";

let memToken = null;
export function getToken() {
  try { return localStorage.getItem("token") || memToken; } catch { return memToken; }
}
export function setToken(t) {
  memToken = t;
  try { t ? localStorage.setItem("token", t) : localStorage.removeItem("token"); } catch { /* storage may be blocked */ }
}

export async function api(path, { method = "GET", body } = {}) {
  const res = await fetch(base() + path, {
    method,
    headers: { "Content-Type": "application/json", ...(getToken() ? { Authorization: `Bearer ${getToken()}` } : {}) },
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const err = new Error(typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail || data));
    err.status = res.status;
    throw err;
  }
  return data;
}

// Live progress: Server-Sent Events. Returns a function that closes the stream.
export function streamRun(runId, after, onStep, onEnd) {
  const url = `${base()}/runs/${runId}/events?after=${after}&token=${encodeURIComponent(getToken() || "")}`;
  const es = new EventSource(url);
  es.addEventListener("step", (e) => onStep(JSON.parse(e.data)));
  es.addEventListener("end", (e) => { onEnd(JSON.parse(e.data)); es.close(); });
  es.onerror = () => { es.close(); onEnd({ status: "disconnected" }); };
  return () => es.close();
}
