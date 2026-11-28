#!/usr/bin/env bash
# Smoke test from inside the cluster: gateway health + full UI->gateway->verdict path.
set -euo pipefail
NS=idea-validator
run() {
  kubectl -n "$NS" run "smoke-$RANDOM" --rm -i --restart=Never --quiet \
    --image=curlimages/curl:8.11.1 --command -- sh -c "$1"
}
echo ">>> gateway /health";   run "curl -sf http://gateway:8000/health"
echo; echo ">>> ui /health";  run "curl -sf http://ui/health"
echo; echo ">>> demo verdict (expect score 70.5)"
OUT=$(run "curl -sf http://gateway:8000/verdict/demo")
echo "$OUT" | grep -q '"score":70.5' || { echo "SMOKE FAILED: $OUT"; exit 1; }
echo; echo "SMOKE OK"
