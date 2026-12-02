import { useState } from "react";

export default function ClarifyForm({ questions = [], onSubmit, busy }) {
  const [answers, setAnswers] = useState({});
  return (
    <section className="card warn" aria-label="clarifying questions">
      <h3>A few quick questions</h3>
      <form onSubmit={(e) => { e.preventDefault(); onSubmit(answers); }}>
        {questions.map((q) => (
          <label key={q.field}>{q.question}
            <input value={answers[q.field] || ""} onChange={(e) => setAnswers({ ...answers, [q.field]: e.target.value })} required />
          </label>
        ))}
        <button disabled={busy}>Continue</button>
      </form>
    </section>
  );
}
