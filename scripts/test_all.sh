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
if [ -f eval/agent/test_agent_eval.py ]; then
  echo ">>> eval/agent"
  (cd eval/agent && python -m pytest -q test_agent_eval.py) || fail=1
fi
exit $fail
