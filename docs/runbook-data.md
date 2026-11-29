# Runbook: collect data, build the knowledge base, measure retrieval

All commands run from the repo root in Ubuntu, against the minikube cluster.

## Collect cards (M4 scouts through M5)
```bash
kubectl -n idea-validator create job --from=cronjob/scout-hn scout-hn-now
kubectl -n idea-validator create job --from=cronjob/scout-github scout-github-now
kubectl -n idea-validator create job --from=cronjob/scout-producthunt scout-ph-now
kubectl -n idea-validator get jobs
kubectl -n idea-validator logs job/scout-hn-now
```

## Count cards per source
```bash
kubectl -n idea-validator exec postgres-0 -- psql -U ideas -d ideas -c "SELECT source, count(*) FROM cards GROUP BY source;"
```

## Build the index (M6i)
```bash
kubectl -n idea-validator create job --from=cronjob/ingest ingest-now
kubectl -n idea-validator logs -f job/ingest-now
```

## Snapshot (so the system does not depend on websites being up)
```bash
kubectl -n idea-validator exec postgres-0 -- psql -U ideas -d ideas -At -c "SELECT row_to_json(c) FROM cards c ORDER BY id" | gzip > data/snapshot/cards.jsonl.gz
```
Restore into an empty database: `python -m ingestion.ingest --load-snapshot /data/snapshot/cards.jsonl.gz`.

## Search
```bash
kubectl -n idea-validator port-forward svc/kb 8016:8000
curl -s localhost:8016/search -H 'content-type: application/json' -d '{"query":"invoice tracking for freelancers","k":5}'
curl -s localhost:8016/stats
```

## Retrieval quality
- CI gate: `pytest eval/retrieval -q` (60-card fixture, fails below `eval/retrieval/baseline.json`).
- Real data: `python eval/retrieval/run_eval.py --live` → judge the CSV → `--score`.
