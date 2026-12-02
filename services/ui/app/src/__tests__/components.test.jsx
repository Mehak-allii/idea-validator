import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import ApprovalPrompt from "../components/ApprovalPrompt.jsx";
import ChallengePanel from "../components/ChallengePanel.jsx";
import ClarifyForm from "../components/ClarifyForm.jsx";
import LiveProgress from "../components/LiveProgress.jsx";
import VerdictCard from "../components/VerdictCard.jsx";

const scores = [
  { dimension: "demand_pain", score: 3.5, confidence: 0.8, evidence_ids: ["card_a#c0"], reason: "Recent posts" },
  { dimension: "competition", score: 2, confidence: 0.7, evidence_ids: ["card_b#c0"], reason: "Crowded" },
  { dimension: "learning", score: 0, confidence: 0, evidence_ids: [], reason: "abstained" },
];
const evidence = [
  { evidence_id: "card_a#c0", name: "Ledgerly", url: "https://a", quote: "q" },
  { evidence_id: "card_b#c0", name: "Invoicer", url: "https://b", quote: "q" },
];
const goBorderline = {
  verdict: "GO", stability: "BORDERLINE", score: 70.5, confidence: 0.78, version: 1, reason: null,
  gates: { evidence: "pass", feasibility: "pass", risk: "pass", duplicate: "pass" }, weights: { demand_pain: 15, competition: 15 },
  scores, weakest_dimension: "competition", versions: { engine: "m11@v1", rubrics: "r1" },
  what_would_make_go: [{ dimension: "competition", from_score: 2, to_score: 3, change: "+1", new_score: 73.5, new_verdict: "GO" }],
  sensitivity: { runs: 14, flipped: 1, flips: [{ change: "weight feasibility x0.80", score: 69.9, verdict: "PIVOT" }] },
};

describe("VerdictCard", () => {
  it("shows GO, BORDERLINE, score, sensitivity and evidence links", () => {
    render(<VerdictCard verdict={goBorderline} evidence={evidence} />);
    expect(screen.getByTestId("verdict-badge")).toHaveTextContent("GO");
    expect(screen.getByText("BORDERLINE")).toBeInTheDocument();
    expect(screen.getByText("70.5")).toBeInTheDocument();
    expect(screen.getByTestId("sensitivity")).toHaveTextContent("weight feasibility x0.80");
    expect(screen.getByText("[Ledgerly]").closest("a")).toHaveAttribute("href", "https://a");
    expect(screen.getByText("abstained", { selector: "i" })).toBeInTheDocument();
    expect(screen.getByText(/What would make it a stable GO/)).toBeInTheDocument();
  });

  it("explains INSUFFICIENT EVIDENCE with what is missing", () => {
    const v = { ...goBorderline, verdict: "INSUFFICIENT_EVIDENCE", stability: "STABLE", score: null,
      reason: "Missing: 1 more platform(s) (have 1, need 2)", gates: { evidence: "fail" }, what_would_make_go: [],
      sensitivity: { runs: 0, flipped: 0, flips: [] } };
    render(<VerdictCard verdict={v} evidence={evidence} />);
    expect(screen.getByTestId("verdict-badge")).toHaveTextContent("INSUFFICIENT EVIDENCE");
    expect(screen.getByTestId("verdict-reason")).toHaveTextContent("Missing: 1 more platform");
    expect(screen.queryByTestId("sensitivity")).toBeNull();
  });
});

describe("LiveProgress", () => {
  it("merges step events and shows spend", () => {
    const events = [
      { step: "retrieve", status: "started", spend: { tokens: 0, pages: 0, steps: 2, cost_usd: 0 } },
      { step: "retrieve", status: "done", ms: 1200, detail: { n_sources: 9 }, spend: { tokens: 0, pages: 4, steps: 3, cost_usd: 0 } },
      { step: "score", status: "started", spend: { tokens: 0, pages: 4, steps: 3, cost_usd: 0 } },
    ];
    render(<LiveProgress events={events} budget={{ max_tokens: 50000, max_cost_usd: 0.05 }} />);
    expect(screen.getByText("Searching the knowledge base")).toBeInTheDocument();
    expect(screen.getAllByRole("listitem")).toHaveLength(2);
    expect(screen.getByTestId("spend")).toHaveTextContent("4 searches");
  });
});

describe("prompts", () => {
  it("approval calls onApprove", () => {
    const onApprove = vi.fn();
    render(<ApprovalPrompt approval={{ step: "score", reason: "tokens 60000 > 50000", spent: { tokens: 100, cost_usd: 0 } }} onApprove={onApprove} />);
    fireEvent.click(screen.getByText("Approve and continue"));
    expect(onApprove).toHaveBeenCalled();
  });

  it("clarify form submits answers by field", () => {
    const onSubmit = vi.fn();
    render(<ClarifyForm questions={[{ field: "customer", question: "Who exactly is the customer?" }]} onSubmit={onSubmit} />);
    fireEvent.change(screen.getByLabelText("Who exactly is the customer?"), { target: { value: "first-year students" } });
    fireEvent.click(screen.getByText("Continue"));
    expect(onSubmit).toHaveBeenCalledWith({ customer: "first-year students" });
  });

  it("challenge panel sends dimension, objection and counter-evidence", () => {
    const onChallenge = vi.fn();
    render(<ChallengePanel scores={scores} evidence={evidence} onChallenge={onChallenge} />);
    fireEvent.change(screen.getByLabelText("dimension"), { target: { value: "competition" } });
    fireEvent.change(screen.getByLabelText("objection"), { target: { value: "Invoicer already does this" } });
    fireEvent.change(screen.getByLabelText("Counter-evidence (optional)"), { target: { value: "card_b#c0" } });
    fireEvent.click(screen.getByText("Submit challenge"));
    expect(onChallenge).toHaveBeenCalledWith({ dimension: "competition", objection: "Invoicer already does this", evidence_ids: ["card_b#c0"] });
  });
});
