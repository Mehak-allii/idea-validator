#!/usr/bin/env bash
# Run the agent evaluation as a Kubernetes Job and save its report.
# Usage: ./scripts/run_eval_job.sh <image-tag> [limit]     (limit 0 = all labelled ideas)
set -euo pipefail
cd "$(dirname "$0")/.."
TAG=${1:?usage: run_eval_job.sh <tag> [limit]}
LIMIT=${2:-0}
NS=idea-validator
kubectl -n $NS create configmap agent-eval --from-file=eval/agent/run_eval.py --from-file=eval/agent/eval_set.json \
  --dry-run=client -o yaml | kubectl apply -f -
kubectl -n $NS delete job agent-eval --ignore-not-found --wait=true
sed -e "s/:TAG/:$TAG/" -e "s/\"LIMIT\"/\"$LIMIT\"/" k8s/eval/agent-eval-job.yaml | kubectl apply -f -
echo ">>> waiting for the eval job (up to 60 min)"
STATUS=1
for _ in $(seq 1 360); do
  OK=$(kubectl -n $NS get job agent-eval -o jsonpath='{.status.succeeded}')
  BAD=$(kubectl -n $NS get job agent-eval -o jsonpath='{.status.failed}')
  if [ "${OK:-0}" -ge 1 ]; then STATUS=0; break; fi
  if [ "${BAD:-0}" -ge 1 ]; then break; fi
  sleep 10
done
mkdir -p eval/results
TS=$(date +%Y%m%dT%H%M%S)
kubectl -n $NS logs job/agent-eval > "eval/results/agent_eval_job_$TS.log" || true
cat "eval/results/agent_eval_job_$TS.log"
kubectl -n $NS exec deploy/agentops -- python -c \
  "import urllib.request;print(urllib.request.urlopen('http://localhost:8000/eval-reports/latest').read().decode())" \
  > "eval/results/agent_eval_$TS.json" || true
echo "saved eval/results/agent_eval_job_$TS.log and eval/results/agent_eval_$TS.json"
exit $STATUS
