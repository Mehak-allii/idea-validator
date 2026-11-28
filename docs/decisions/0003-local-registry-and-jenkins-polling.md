Title:     Local cluster registry + Jenkins SCM polling
Status:    Accepted
Context:   Jenkins runs on a laptop (WSL); GitHub webhooks cannot reach it. Images must be pushed somewhere the cluster can pull from.
Options:   (1) GHCR + ngrok webhook, (2) minikube registry addon + SCM polling every 2 min, (3) `minikube image load` without a registry
Decision:  (2).
Why:       No public exposure of the laptop, no image pull secrets, still a real build -> tag (SHA) -> push -> deploy pipeline.
Cost:      Up to 2 min delay after merge; registry only exists while minikube runs.
AI use:    Drafted by AI; tested by us on our cluster.
