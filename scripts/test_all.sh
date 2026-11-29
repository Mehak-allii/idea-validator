#!/usr/bin/env bash
# Run every service's unit tests (each service is tested from its own folder).
set -euo pipefail
cd "$(dirname "$0")/.."
fail=0
for d in services/*/ jobs/*/; do
  [ -d "$d/tests" ] || continue
  echo ">>> $d"
  (cd "$d" && python -m pytest -q) || fail=1
done
exit $fail
