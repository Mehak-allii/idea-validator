#!/usr/bin/env bash
# Load the gateway so the HPA scales it out, then remove the load (watch with: kubectl -n idea-validator get hpa -w)
set -euo pipefail
NS=idea-validator
MIN=${1:-4}
kubectl -n $NS create deployment loadgen --image=curlimages/curl:8.11.1 --replicas=4 --dry-run=client -o yaml -- \
  sh -c 'while true; do curl -s -o /dev/null http://gateway:8000/verdict/demo; done' | kubectl apply -f -
echo ">>> load running for $MIN minutes; HPA status every 30 s"
for i in $(seq 1 $((MIN * 2))); do
  kubectl -n $NS get hpa gateway --no-headers; sleep 30
done
kubectl -n $NS get pods -l app=gateway
kubectl -n $NS delete deployment loadgen
echo ">>> load removed; the HPA scales back down after its 5-minute stabilisation window"
