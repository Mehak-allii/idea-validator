# Runbook: fine-tuned scorer (M10 / M10t)

| Step | Command (WSL, repo root) |
|---|---|
| Draft data | `python -m finetune.build_dataset --ideas 60` (from `jobs/finetune`) |
| Split + hand-check sheet | `python -m finetune.build_dataset --split` |
| Apply hand checks | `python -m finetune.build_dataset --apply-checks ../../data/finetune/handcheck.csv` |
| Train | `jobs/finetune/train_colab.ipynb` on Colab T4 |
| Upload model | `kubectl -n idea-validator cp scorer-ft-q4_k_m.gguf <pod>:/models/scorer-ft-q4_k_m.gguf -c scorer` then `kubectl -n idea-validator rollout restart deploy/scorer` |
| Compare | `python -m finetune.evaluate --base http://localhost:8081 --tuned http://localhost:8082` |
| Turn on | `kubectl -n idea-validator patch configmap app-config --type merge -p '{"data":{"USE_FINETUNED":"1"}}'` then restart validators |
| Turn off (rollback) | same patch with `"0"` |
