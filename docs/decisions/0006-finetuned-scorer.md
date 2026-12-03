# 0006 Fine-tuned scorer: Qwen2.5-1.5B QLoRA served by llama.cpp

**Status:** accepted (Phase 4)

## Context
The scoring step (M9) calls a hosted 70B model for every dimension. That costs money per run, adds network latency
and means scoring depends on another company's uptime. The guide asks for one fine-tuned model that is compared
honestly against the base model and the hosted model.

## Decision
- Fine-tune **Qwen2.5-1.5B-Instruct** with QLoRA (r=16, alpha=16, lr 2e-4, 3 epochs) on free Colab (T4).
- Data: the hosted model drafts labels from our **real knowledge base** (60 ideas × 6 dimensions + abstain cases);
  the split is **by idea** (80/20) so no idea appears in both train and test; 60 test labels are checked by hand.
- Export to GGUF q4_k_m (~1 GB) and serve it with the **llama.cpp server** as a sidecar in the M10 pod.
  M10 builds the same prompt as training, forces JSON with a schema, validates, retries once and drops invented
  evidence ids.
- M9 uses M10 only when `USE_FINETUNED=1`. Any failure falls back to the hosted model, and the fallback is
  recorded in the response and the run trace.
- Weights are not committed to git (`*.gguf` is ignored); they are attached to a GitHub Release.

## Consequences
- Scoring cost drops to zero per call and works without internet; CPU latency is higher than the hosted API.
- A 1.5B model is weaker at reasoning, so `eval/results/finetune_comparison.md` reports where it does worse.
- If the model is missing, the system still works (fallback), so a bad model can never block a deploy.
