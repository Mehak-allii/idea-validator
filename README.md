# Idea Generator with Go / No-Go

CS4032 Software Construction and Development, semester project.
An interactive multi-agent system that proposes and validates student project ideas.
It returns **GO / PIVOT / NO-GO / INSUFFICIENT EVIDENCE**, with evidence, from a deterministic Verdict Engine (M11).

- Machine setup (Windows + WSL Ubuntu, everything on D:): see [`docs/SETUP-WINDOWS.md`](docs/SETUP-WINDOWS.md)
- Report (PDF): [`docs/report/report.pdf`](docs/report/report.pdf) · decisions: [`docs/decisions/`](docs/decisions/) · AI-usage log: [`docs/ai-usage-log.md`](docs/ai-usage-log.md) · contribution: [`docs/contribution.md`](docs/contribution.md)
- Team: Mehak Ali (24i-3155, lead) · Roshail Ahmad (24i-3163)

## Modules → services

| Module | Folder | Image |
|---|---|---|
| M1 Web UI | `services/ui` | `idea-ui` |
| M1 API Gateway + M2 Profile/Session/Cache (layered routes/services/repositories) | `services/gateway` | `idea-gateway` |
| M3 Orchestrator | `services/orchestrator` | `idea-orchestrator` |
| M4 Scouts (CronJobs) | `services/scouts` | `idea-scouts` |
| M5 Tool Layer (only route to the internet) | `services/tools` | `idea-tools` |
| M6 Knowledge Base (RAG) | `services/kb` | `idea-kb` |
| M6i Ingestion jobs | `jobs/ingestion` | `idea-ingestion` |
| M7 Niche & Trend Analyst | `services/analyst` | `idea-analyst` |
| M8 Idea Generator agents | `services/ideation` | `idea-ideation` |
| M9 Validation agents | `services/validators` | `idea-validators` |
| M10 Scoring model server | `services/scorer` | `idea-scorer` |
| M10t Fine-tuning pipeline | `jobs/finetune` (Colab notebook, weights in GitHub Release `m10-r1`) | |
| M11 Verdict Engine | `services/verdict` | `idea-verdict` |
| M12 Critic & Guardrails | `services/critic` | `idea-critic` |
| M13 AgenticOps | `services/agentops` | `idea-agentops` |
| M14 Platform | `.github/workflows`, `Jenkinsfile`, `k8s/`, `scripts/` | |

## Quick start: local development (docker-compose)

```bash
cp .env.example .env            # then fill in values (never commit .env)
docker compose up --build -d
docker compose ps
curl http://localhost:8001/health          # gateway
curl http://localhost:8001/verdict/demo    # gateway -> verdict engine, expect "score": 70.5
# UI: open http://localhost:8080 in your Windows browser
docker compose down
```

## Run the tests

```bash
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
./scripts/lint.sh        # ruff + mypy
./scripts/test_all.sh    # unit + behaviour tests for every service and job (140+ tests)
```

## Deploy to Kubernetes (minikube)

One-time cluster setup:
```bash
minikube start --driver=docker --cni=calico --cpus=4 --memory=8192
minikube addons enable metrics-server
minikube addons enable ingress
minikube addons enable registry
./scripts/registry_proxy.sh          # makes the cluster registry reachable as localhost:5000
```

Create secrets (from your local `.env`, never committed):
```bash
kubectl apply -f k8s/base/namespace.yaml
kubectl -n idea-validator create secret generic app-secrets --from-env-file=.env
```

Build, push, deploy, test:
```bash
TAG=$(git rev-parse --short=7 HEAD)
./scripts/build_all.sh $TAG
./scripts/push_images.sh $TAG
./scripts/deploy.sh $TAG
./scripts/smoke_test.sh
kubectl get pods -n idea-validator
```

Open the app from Windows:
```bash
kubectl -n ingress-nginx port-forward svc/ingress-nginx-controller 8088:80
# browse http://localhost:8088   (API is at http://localhost:8088/api/health)
```

Rollout and rollback:
```bash
kubectl -n idea-validator rollout status deploy/gateway
kubectl -n idea-validator rollout history deploy/gateway
kubectl -n idea-validator rollout undo deploy/gateway
```

## CI/CD

- **GitHub Actions** (`.github/workflows/pr-checks.yml`), on every pull request: lint and type checks, unit tests, Kubernetes manifest validation, Docker build and Trivy scan for all 13 images.
- **Jenkins** (`Jenkinsfile`), after merge (SCM polling every 2 min) and nightly: unit tests → build (tag = commit SHA) → push → deploy → smoke test → nightly evaluation. Any failure stops the pipeline. If the smoke test fails, the deployments are rolled back.

Start Jenkins: `./jenkins/run_jenkins.sh` (then see `docs/SETUP-WINDOWS.md`, section "Jenkins").

## Verdict rules

The rules live in `config/verdict.json`. They are deployed as the `verdict-config` ConfigMap: weights per goal, `t_go`, `t_no`, `floor`, `min_confidence`, sensitivity settings. The language model never decides the verdict.

## Team

| Member | Role |
|---|---|
| Mehak | Lead: M3, M6, M7, M8, M9, M10, M11, M12, M13, Kubernetes, Jenkins |
| Roshail | M1 UI and gateway, M2, M4, M5, M6i ingestion, retrieval queries, GitHub Actions |

See `docs/contribution.md` and `docs/ai-usage-log.md`.

## Evaluation and operations

```bash
./scripts/run_eval_job.sh $(git rev-parse --short=7 HEAD) 8     # agent evaluation Job (8 labelled ideas + 4 behaviour tests)
python eval/agent/tune_thresholds.py eval/results/agent_eval_*.json   # verdict tuning, before/after matrices
python eval/retrieval/run_eval.py --fixture-memory                 # retrieval quality on the fixture
./scripts/netpol_test.sh                                           # only M5 reaches the internet
./scripts/hpa_demo.sh 4                                            # load the gateway, watch the HPA scale
./scripts/resources_report.sh                                      # kubectl top -> requests/limits
kubectl -n idea-validator port-forward svc/agentops 8013:8000      # dashboard: http://localhost:8013/dashboard
```

Results are in `eval/results/`: `agent_eval_*.json`, `threshold_tuning.md`, `finetune_comparison.md`, `resources.md`, `live_judgments.csv`.
