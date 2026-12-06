# AI-usage log

Tool used throughout: **Claude (Anthropic)**, in one long chat. Every AI-written change went through a pull request,
our own review, CI (lint, type checks, tests, Trivy) and, for cluster changes, a Jenkins deploy we watched.
Evaluation labels, hand-checks and relevance judgements are our own decisions.

| Date | Phase | What we asked for | What we checked or changed ourselves | Why |
|---|---|---|---|---|
| 2026-11-27 | 0 | Read both project PDFs, make a phased plan; set up WSL, Docker Engine and minikube on drive D: | Chose the 70/30 split and module ownership; fixed WSL DNS (resolv.conf, Docker daemon DNS) and iptables-legacy on Roshail's machine when the suggested setup failed | Deadline 6 Dec; C: drive was full |
| 2026-11-28 | 1 | Service skeletons, Dockerfiles, docker-compose, Kubernetes manifests, M11 Verdict Engine + 26 tests, GitHub Actions workflow, Jenkinsfile, scripts | Changed the Postgres port to 5433 (5432 taken), set up branch protection and required checks, fixed Trivy CRITICAL findings (base image upgrades), rebuilt Jenkins on LTS with Docker CLI and buildx | Thin end-to-end version on Kubernetes early |
| 2026-11-29 | 2 | M5 tool layer, M4 scouts, M6i ingestion, M6 hybrid search with reranking, retrieval evaluation | Ran the scouts and ingestion on our cluster (3,306 cards), fixed CI by rebasing on main, removed stale stub tests, upgraded fastembed/Pillow for CVEs | Real knowledge base instead of fixtures |
| 2026-11-30 | 2 | Retrieval fixture (60 cards, 20 labelled queries) and CI gate | Wrote and checked the labelled queries; judged 252 live query–card pairs ourselves (AI suggestions shown in a separate column) | Measure retrieval honestly |
| 2026-12-02 | 3 | Rubrics, validators, critic, ideation, orchestrator state machine, gateway, React UI | Ran the UI end to end, wrote the challenge objections, recovered a diverged local `main`, re-ran PRs after the GitHub Actions outage | Working product for screenshots 12–17 |
| 2026-12-03 | 3 | Fixes for a withdrawn Groq model (404) and reasoning-model JSON failures; stray "0" on the verdict card | Picked `openai/gpt-oss-120b` from our own model list; verified fixes in the live UI | Hosted model changed under us |
| 2026-12-03 | 4 | Fine-tuning pipeline (dataset builder, Colab QLoRA notebook, comparison script), M10 scorer service, validator fallback | Trained on Colab ourselves; found the duplicate `SCORER_URL` that broke a deploy | Fine-tuned scorer requirement |
| 2026-12-04 | 4 | Re-draft of abstained rows after a prompt/id bug; KB retry; Colab export fix | **Roshail hand-checked all 72 test labels (changed 29)**; re-downloaded a truncated base model file we found | Ground truth must be human |
| 2026-12-04 | 5 | M13 AgentOps (traces, replay, metrics, drift, dashboard), evaluation job and set, threshold tuner, ops scripts | Labelled the 16 evaluation ideas (Mehak drafted, Roshail reviewed); ran the job, the NetworkPolicy test and the HPA demo | AgenticOps requirement |
| 2026-12-05 | 5 | Diagnosis and fixes: kb OOM-kill, Postgres liveness restarts, recorded-response behaviour tests, hidden-text sanitising, configurable verdict gates | Confirmed each cause from `kubectl describe`/events before applying the fix | Evaluation runs were failing |
| 2026-12-06 | 6 | Report draft, README, this log, contribution table | Filled in final numbers, hours, screenshots and signatures; edited the report | Final submission |
