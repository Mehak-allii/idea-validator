#!/usr/bin/env bash
# Push all images to the registry (minikube registry addon, reached on localhost:5000).
set -euo pipefail
cd "$(dirname "$0")/.."
TAG="${1:-$(git rev-parse --short=7 HEAD)}"
REG="${REGISTRY:-localhost:5000}"
while read -r svc; do
  [ -z "$svc" ] && continue
  docker push "$REG/idea-$svc:$TAG"
done < scripts/services.txt
