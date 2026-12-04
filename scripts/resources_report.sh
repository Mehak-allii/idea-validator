#!/usr/bin/env bash
# Measure real usage with `kubectl top` and suggest requests/limits (requests = observed x1.3, limits = 3x requests).
# Run it a few times during and after a busy period (e.g. right after the eval job) and keep the largest values.
set -euo pipefail
NS=idea-validator
mkdir -p eval/results
OUT=eval/results/resources.md
{
  echo "# Resource measurement ($(date -u +%Y-%m-%dT%H:%MZ))"
  echo
  echo "| pod/container | CPU used | memory used | suggested request | suggested limit |"
  echo "|---|---|---|---|---|"
  kubectl -n $NS top pods --containers --no-headers | while read -r pod cont cpu mem; do
    c=${cpu%m}; m=${mem%Mi}
    rc=$(( (c * 13 / 10) < 20 ? 20 : (c * 13 / 10) )); rm=$(( (m * 13 / 10) < 64 ? 64 : (m * 13 / 10) ))
    echo "| ${pod%-*-*}/$cont | ${cpu} | ${mem} | cpu ${rc}m, mem ${rm}Mi | cpu $((rc * 3))m, mem $((rm * 3 / 2))Mi |"
  done
} | tee $OUT
echo; echo "saved $OUT"
