import { useEffect, useState } from "react";
import { api, getToken, setToken } from "./api.js";
import DiscoverPage from "./pages/DiscoverPage.jsx";
import HistoryPage from "./pages/HistoryPage.jsx";
import Login from "./pages/Login.jsx";
import ProfilePage from "./pages/ProfilePage.jsx";
import RunView from "./pages/RunView.jsx";
import ValidatePage from "./pages/ValidatePage.jsx";

export default function App() {
  const [me, setMe] = useState(null);
  const [tab, setTab] = useState("validate");
  const [runId, setRunId] = useState(null);
  const [prefill, setPrefill] = useState(null);

  useEffect(() => {
    if (getToken()) api("/me").then(setMe).catch(() => setToken(null));
  }, []);

  if (!me) return <Login onLogin={(u) => api("/me").then(setMe).catch(() => setMe(u))} />;
  const needsProfile = !me.profile;
  const go = (t) => { setTab(t); setRunId(null); };

  return (
    <div className="app">
      <nav>
        <b>Idea Validator</b>
        {["discover", "validate", "history", "profile"].map((t) => (
          <button key={t} className={tab === t ? "active" : ""} onClick={() => go(t)}>{t[0].toUpperCase() + t.slice(1)}</button>
        ))}
        <span className="spacer" />
        <span className="muted">{me.username}</span>
        <button className="link" onClick={() => { setToken(null); setMe(null); }}>Log out</button>
      </nav>
      <main>
        {needsProfile && tab !== "profile" ? (
          <section className="card warn"><p>Set up your profile first so feasibility can be judged for you.</p>
            <button onClick={() => go("profile")}>Go to profile</button></section>
        ) : runId ? (
          <RunView key={runId} runId={runId} onNewRun={setRunId} />
        ) : tab === "profile" ? (
          <ProfilePage profile={me.profile} onSaved={(p) => setMe({ ...me, profile: p })} />
        ) : tab === "discover" ? (
          <DiscoverPage onValidate={(idea) => { setPrefill(idea); setTab("validate"); }} />
        ) : tab === "history" ? (
          <HistoryPage onOpen={setRunId} />
        ) : (
          <ValidatePage key={JSON.stringify(prefill)} initial={prefill} onStarted={(id) => setRunId(id)} />
        )}
      </main>
    </div>
  );
}
