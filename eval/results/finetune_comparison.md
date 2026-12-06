# Fine-tuning comparison (72 hand-checked test examples)

| System | MAE ↓ | Within 1 ↑ | Valid JSON ↑ | Real evidence ids ↑ | Latency (ms) | Cost / 100 scores |
|---|---|---|---|---|---|---|
| base (Qwen2.5-1.5B) | 1.41 | 0.514 | 1.0 | 0.629 | 36274 | $0.0 |
| fine-tuned (LoRA) | 1.299 | 0.556 | 1.0 | 0.984 | 23320 | $0.0 |
| hosted (openai/gpt-oss-120b) | 1.069 | 0.722 | 1.0 | 0.452 | 684 | $0.0215 |

Cases where fine-tuning did worse than the base model: 19 (by dimension: {'demand_pain': 3, 'feasibility': 3, 'differentiation': 2, 'learning': 5, 'competition': 4, 'risk': 2}).
Example: ft_card_311b2bb999:demand_pain — human 0.0, base 2.0, fine-tuned 2.5.

Cases where the fine-tuned model was more than 1 point further from the human score than the hosted model: 15.
Example (did not help): ft_card_fcaf4b40dd:learning (learning) — human 4.0, hosted 4.0, fine-tuned 0.0; fine-tuned reason: "no supporting evidence"
