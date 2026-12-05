# Threshold tuning (32 labelled runs from 3 eval file(s))
## Current: T_go=70, T_no=50 → accuracy 0.094
| expected \ got | GO | PIVOT | NO-GO | INSUFFICIENT_EVIDENCE |
|---|---|---|---|---|
| GO | 0 | 0 | 1 | 1 |
| PIVOT | 0 | 0 | 1 | 1 |
| NO-GO | 0 | 0 | 0 | 2 |
| INSUFFICIENT_EVIDENCE | 0 | 0 | 0 | 3 |

## Best: T_go=70, T_no=50 → accuracy 0.094
| expected \ got | GO | PIVOT | NO-GO | INSUFFICIENT_EVIDENCE |
|---|---|---|---|---|
| GO | 0 | 0 | 1 | 1 |
| PIVOT | 0 | 0 | 1 | 1 |
| NO-GO | 0 | 0 | 0 | 2 |
| INSUFFICIENT_EVIDENCE | 0 | 0 | 0 | 3 |

## All settings (top 10)
| T_go | T_no | accuracy |
|---|---|---|
| 70 | 50 | 0.094 |
| 65 | 50 | 0.094 |
| 70 | 45 | 0.094 |
| 70 | 55 | 0.094 |
| 75 | 50 | 0.094 |
| 60 | 50 | 0.094 |
| 65 | 45 | 0.094 |
| 65 | 55 | 0.094 |
| 70 | 40 | 0.094 |
| 70 | 60 | 0.094 |

Decision: keep the current thresholds (with only 32 labelled ideas, a change of one or two ideas is noise; re-check after more runs).
