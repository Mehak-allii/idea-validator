#!/usr/bin/env bash
# Deploy everything to Kubernetes with images tagged TAG.
# Usage: scripts/deploy.sh [TAG]
set -euo pipefail
cd "$(dirname "$0")/.."
TAG="${1:-$(git rev-parse --short=7 HEAD)}"
NS=idea-validator

kubectl apply -f k8s/base/namespace.yaml
# Verdict rules come from one file (config/verdict.json) -> ConfigMap
kubectl -n "$NS" create configmap verdict-config --from-file=verdict.json=config/verdict.json \
  --dry-run=client -o yaml | kubectl apply -f -
kubectl -n "$NS" create configmap rubrics --from-file=rubrics/ --dry-run=client -o yaml | kubectl apply -f -
# Secrets must exist already (see README step "Create secrets")
kubectl -n "$NS" get secret app-secrets >/dev/null || { echo "ERROR: secret app-secrets missing"; exit 1; }

kubectl kustomize k8s/base \
  | sed -E "s#(image: localhost:5000/idea-[a-z]+):TAG#\1:${TAG}#g" \
  | kubectl apply -f -

# Restart verdict so a changed ConfigMap is picked up
kubectl -n "$NS" rollout restart deploy/verdict deploy/validators >/dev/null
for d in $(kubectl -n "$NS" get deploy -o name); do
  kubectl -n "$NS" rollout status "$d" --timeout=180s
done
echo "deployed tag $TAG"
