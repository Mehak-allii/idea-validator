# Verdict tuning (16 labelled runs, 16 replayed exactly through M11, 1 eval file(s))

## Before: t_go=70, t_no=50, min_sources=3, min_platforms=2, effort_slack=1.0 → accuracy 0.375, false GO on NO-GO ideas: 0

| expected \ got | GO | PIVOT | NO-GO | INSUFFICIENT_EVIDENCE |
|---|---|---|---|---|
| GO | 0 | 1 | 0 | 3 |
| PIVOT | 0 | 1 | 3 | 1 |
| NO-GO | 0 | 0 | 2 | 2 |
| INSUFFICIENT_EVIDENCE | 0 | 0 | 0 | 3 |

## After (best): t_go=60, t_no=50, min_sources=3, min_platforms=2, effort_slack=1.0 → accuracy 0.438, false GO on NO-GO ideas: 0

| expected \ got | GO | PIVOT | NO-GO | INSUFFICIENT_EVIDENCE |
|---|---|---|---|---|
| GO | 1 | 0 | 0 | 3 |
| PIVOT | 0 | 1 | 3 | 1 |
| NO-GO | 0 | 0 | 2 | 2 |
| INSUFFICIENT_EVIDENCE | 0 | 0 | 0 | 3 |

## Top 10 settings (fewest false GOs, then accuracy, then closest to current)

| t_go | t_no | min_sources | min_platforms | effort_slack | accuracy | false GO |
|---|---|---|---|---|---|---|
| 60 | 50 | 3 | 2 | 1.0 | 0.438 | 0 |
| 60 | 45 | 3 | 2 | 1.0 | 0.438 | 0 |
| 60 | 55 | 3 | 2 | 1.0 | 0.438 | 0 |
| 60 | 50 | 3 | 2 | 1.25 | 0.438 | 0 |
| 60 | 40 | 3 | 2 | 1.0 | 0.438 | 0 |
| 60 | 45 | 3 | 2 | 1.25 | 0.438 | 0 |
| 60 | 55 | 3 | 2 | 1.25 | 0.438 | 0 |
| 60 | 50 | 3 | 2 | 1.5 | 0.438 | 0 |
| 60 | 40 | 3 | 2 | 1.25 | 0.438 | 0 |
| 60 | 45 | 3 | 2 | 1.5 | 0.438 | 0 |

Decision: apply t_go=60 in config/verdict.json. With 16 labelled ideas each idea is 6% of accuracy, so only clear gains are applied, and the values are re-checked on the next evaluation.
