# 0007 AgentOps built on trace events, not a tracing vendor

**Status:** accepted (Phase 5)

## Context
We need traces, replay, a dashboard, drift detection and a nightly evaluation, on a laptop cluster,
with no budget and with NetworkPolicy blocking internet access for everything except M5.

## Decision
- The orchestrator already posts one event per step (start/end, ms, cumulative spend, detail). M13 stores
  them in Postgres (`traces`) and computes everything from them: per-run summaries, p50/p95 latency per
  step, tokens and cost per run, abstain, fallback, pause and failure rates.
- **Replay** re-sends the recorded `verdict_request` to M11 and checks the verdict and score are identical.
  Only the verdict step is replayed: LLM scoring is not deterministic, the engine is.
- **Drift** compares per-dimension score distributions of the oldest vs newest runs with PSI
  (0.1 watch, 0.25 drift) and mean shift (≥ 0.75 = drift), plus verdict mix, abstain and fallback rates.
- The **dashboard** is server-rendered HTML from M13 (no JavaScript, no external assets), so it works
  behind the NetworkPolicy and needs no extra service.
- **Evaluation** runs 16 labelled ideas plus 4 behaviour tests as a Kubernetes Job (orchestrator image, so
  no internet needed); the report is stored in M13. Jenkins runs it nightly (8 ideas, to save LLM quota)
  and fails the build if accuracy < 0.5 or a behaviour test fails.
- **Thresholds** are tuned offline by replaying T_go/T_no over saved eval results (gate verdicts unaffected).

## Consequences
- No new infrastructure (Grafana/Prometheus/Langfuse); everything is one FastAPI service plus Postgres.
- Tracing is best effort (2 s timeout); a tracing outage never fails a run.
- 16 labelled ideas is a small set: accuracy moves a lot per idea, so threshold changes are only made when
  the gain is clear, and the decision is written in `eval/results/threshold_tuning.md`.
