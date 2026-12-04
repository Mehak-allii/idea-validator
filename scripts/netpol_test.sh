#!/usr/bin/env bash
# NetworkPolicy test (screenshot 11): only M5 (tools) may reach the internet; every other pod is blocked.
set -uo pipefail
NS=idea-validator
probe='import urllib.request,sys
try:
    urllib.request.urlopen("https://api.github.com", timeout=6); print("REACHED internet")
except Exception as e:
    print("BLOCKED:", e.__class__.__name__); sys.exit(1)'
echo ">>> gateway  -> https://api.github.com   (expect BLOCKED)"
kubectl -n $NS exec deploy/gateway -- python -c "$probe"; G=$?
echo ">>> scorer   -> https://api.github.com   (expect BLOCKED)"
kubectl -n $NS exec deploy/scorer -c scorer -- python -c "$probe"; S=$?
echo ">>> tools(M5)-> https://api.github.com   (expect REACHED)"
kubectl -n $NS exec deploy/tools -- python -c "$probe"; T=$?
echo ">>> gateway  -> http://tools:8000/health (internal traffic, expect REACHED)"
kubectl -n $NS exec deploy/gateway -- python -c \
  'import urllib.request;print("REACHED", urllib.request.urlopen("http://tools:8000/health",timeout=5).read().decode())'; I=$?
echo
if [ $G -ne 0 ] && [ $S -ne 0 ] && [ $T -eq 0 ] && [ $I -eq 0 ]; then echo "NETWORK POLICY OK"; else echo "NETWORK POLICY TEST FAILED"; exit 1; fi
