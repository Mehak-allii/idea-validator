#!/usr/bin/env bash
# ruff for the whole repo, mypy per service (each service has its own src/ package).
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$(pwd)"
ruff check .
for d in services/*/; do
  [ -d "$d/src" ] || continue
  echo ">>> mypy $d"
  (cd "$d" && mypy --config-file "$ROOT/pyproject.toml" src)
done
if [ -d jobs/finetune/finetune ]; then
  echo ">>> mypy jobs/finetune"
  (cd jobs/finetune && mypy --config-file "$ROOT/pyproject.toml" finetune)
fi
if [ -d jobs/ingestion/ingestion ]; then
  echo ">>> mypy jobs/ingestion"
  (cd jobs/ingestion && mypy --config-file "$ROOT/pyproject.toml" ingestion)
fi
