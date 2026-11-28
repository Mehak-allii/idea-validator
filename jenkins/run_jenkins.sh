#!/usr/bin/env bash
# Start Jenkins on http://localhost:8090. Data is kept in the jenkins_home Docker volume.
set -euo pipefail
cd "$(dirname "$0")"
docker build -t idea-jenkins:local .
docker rm -f jenkins >/dev/null 2>&1 || true
docker run -d --name jenkins --restart unless-stopped \
  --network host \
  -v jenkins_home:/var/jenkins_home \
  -v /var/run/docker.sock:/var/run/docker.sock \
  -e JENKINS_OPTS="--httpPort=8090" \
  idea-jenkins:local
echo "Jenkins starting on http://localhost:8090"
echo "Initial admin password (wait ~30s):"
sleep 30; docker exec jenkins cat /var/jenkins_home/secrets/initialAdminPassword || true
