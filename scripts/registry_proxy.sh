#!/usr/bin/env bash
# Makes the minikube registry reachable as localhost:5000 from your Docker (and Jenkins).
set -euo pipefail
docker rm -f registry-proxy >/dev/null 2>&1 || true
docker run -d --name registry-proxy --restart unless-stopped --network=host \
  alpine/socat "TCP-LISTEN:5000,reuseaddr,fork" "TCP:$(minikube ip):5000"
echo "registry reachable at localhost:5000"
