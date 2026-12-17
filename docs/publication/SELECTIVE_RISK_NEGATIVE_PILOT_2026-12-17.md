# Selective risk and between-parent calibration: negative development diagnostic

Follow-up to #241 and the same exact archived 18 validation runs, 20,876 common rows from two physical parents. No new fitting or threshold selection. This is post-hoc, not a registered confirmatory hypothesis. At 2s, observed positive prevalence and mean original Platt probabilities differ:

| Parent | Rows | Prevalence | LOG mean | GBT mean | LOG Brier | GBT Brier |
|---|---:|---:|---:|---:|---:|---:|
| V2_01_easy | 10366 | .030870 | .384258 | .137419 | .161013 | .055850 |
| V2_02_medium | 10510 | .026641 | .119404 | .060594 | .034491 | .027110 |

The larger overprediction on V2_01_easy is descriptive evidence of calibration heterogeneity, not proof of a particular causal domain shift mechanism.

Test fixed label-free disagreement gate max_h abs(LOG-Platt_h - GBT-Platt_h) <= d. Use original probabilities, not post-projection values. Report accepted fraction and retained positive-window fraction at 2s, plus accepted/abstained loss. Do not select d from these outcomes. These values were locally recomputed from actual ZIP; workflow replication pending.

| d | Accepted rows | Availability | Positive rows retained | Positive-window coverage | LOG conditional Brier | GBT conditional Brier |
|---|---:|---:|---:|---:|---:|---:|
| .10 | 4 | .0192% | 0/600 | 0% | .013590 | .008766 |
| .25 | 90 | .4311% | 2/600 | .3333% | .037763 | .041251 |
| .50 | 10564 | 50.6036% | 420/600 | 70% | .072688 | .061285 |
| 1.00 | 20876 | 100% | 600/600 | 100% | .097316 | .041381 |

Simple agreement is insufficient for trustworthy selective prediction: strict agreement nearly removes availability, and moderate agreement worsens GBT conditional Brier. Positive-window coverage is not event-level recall, and abstention is not equivalent to a safe stop or a negative prediction. Need independently calibrated support/shift diagnostics, availability constraints, explicit operational fallback and matched utility. No threshold recommended, no guarantee, no held-out access.