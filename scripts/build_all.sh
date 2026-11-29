#!/usr/bin/env bash
# Build one image per module, tagged by commit SHA (never only latest).
# Usage: scripts/build_all.sh [TAG]   (default: short git SHA)
set -euo pipefail
cd "$(dirname "$0")/.."
TAG="${1:-$(git rev-parse --short=7 HEAD)}"
REG="${REGISTRY:-localhost:5000}"
while read -r svc; do
  [ -z "$svc" ] && continue
  ctx="services/$svc"; [ -d "$ctx" ] || ctx="jobs/$svc"
  echo ">>> building $svc:$TAG from $ctx"
  docker build -t "$REG/idea-$svc:$TAG" "$ctx"
done < scripts/services.txt
echo "built all images with tag $TAG"
