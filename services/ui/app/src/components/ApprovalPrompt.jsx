export default function ApprovalPrompt({ approval, onApprove, busy }) {
  return (
    <section className="card warn" aria-label="approval needed">
      <h3>Budget limit reached</h3>
      <p>The next step ({approval?.step}) would go over the budget: <b>{approval?.reason}</b>.</p>
      <p className="muted">Spent so far: {approval?.spent?.tokens} tokens, ${Number(approval?.spent?.cost_usd || 0).toFixed(4)}.</p>
      <button onClick={onApprove} disabled={busy}>Approve and continue</button>
    </section>
  );
}
