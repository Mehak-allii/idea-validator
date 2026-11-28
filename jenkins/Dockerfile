# Jenkins with Docker CLI + kubectl + Python (for tests). Uses the host Docker via the mounted socket.
FROM jenkins/jenkins:2.479.2-lts-jdk17
USER root
RUN apt-get update && apt-get install -y --no-install-recommends \
      docker.io python3 python3-pip python3-venv curl git \
 && rm -rf /var/lib/apt/lists/* \
 && curl -fsSLo /usr/local/bin/kubectl "https://dl.k8s.io/release/v1.31.4/bin/linux/amd64/kubectl" \
 && chmod +x /usr/local/bin/kubectl
# Runs as root so it can use /var/run/docker.sock (local course setup only).
USER root
