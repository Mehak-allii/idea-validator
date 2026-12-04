# Fine-tuning comparison (72 hand-checked test examples)

| System | MAE ↓ | Within 1 ↑ | Valid JSON ↑ | Real evidence ids ↑ | Latency (ms) | Cost / 100 scores |
|---|---|---|---|---|---|---|
| base (Qwen2.5-1.5B) | None | None | 0.0 | None | None | $0.0 |
| fine-tuned (LoRA) | 1.729 | 0.444 | 1.0 | 0.969 | 24577 | $0.0 |
| hosted (openai/gpt-oss-120b) | 1.062 | 0.764 | 1.0 | 0.4 | 997 | $0.0214 |

Cases where fine-tuning did worse than the base model: 0 (by dimension: {}).
