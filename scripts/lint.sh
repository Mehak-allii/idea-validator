#!/usr/bin/env bash
# ruff for the whole repo, mypy per service (each service has its own src/ package).
set -euo pipefail
cd "$(dirname "$0")/.."
ruff check .
for d in services/*/; do
  [ -d "$d/src" ] || continue
  echo ">>> mypy $d"
  (cd "$d" && mypy src)
done
