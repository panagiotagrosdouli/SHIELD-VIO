# Fixed exploratory gradient boosting reference

A required learned baseline is added as a fixed post-hoc development experiment, not a confirmatory comparison. Use the same immutable 54-run, six-physical-sequence corpus and six fully observed raw features as the existing pilot. Require identical eligible rows and crossing predecessor support using the causal-history guard. Compare covariance trace, logistic regression (1000 iterations, existing L2 defaults), and gradient boosting (50 trees, depth 2, learning rate 0.05, minimum leaf 40, seed 1729, sklearn 1.6.1); no tuning. Fit only on train, Platt only on calibration, exact corrected event threshold on validation at 0.2 false alerts per non-warning minute. Report all five horizons, per-sequence ranking, discrimination, Brier/NLL, reliability, warning events and timely recall. Archive predictions with support, identities and JSON model parameters.

These fixed parameters are chosen for a small exploratory reference, not optimized or claimed superior. Validation has been repeatedly inspected. Correlated time windows and six physical sequences limit inference. Do not select or seal a confirmatory model from this pilot, or open held-out data. The tree JSON is an audit representation, not a validated deployment loader. Real execution and artifact review pending.

## Completed execution and independent artifact inspection

[Run 50007768873](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/50007768873) completed successfully. Artifact [17094609840](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/50007768873/artifacts/17094609840) was downloaded and independently verified: ZIP SHA-256 `f9d59f43a907ef65c09465ff02dfae87ec446a75d8c7bfb1f9e2f100261b858f`. The archive contains 21 files, including the report, five horizon-specific prediction sets, identities and both model records. The following values are read from fixed_tree_report.json, not inferred from CI success.

| Horizon (s) | Covariance AP | Logistic AP | GBT AP | Covariance detected/timely | Logistic detected/timely | GBT detected/timely |
|---:|---:|---:|---:|---:|---:|---:|
| 0.5 | 0.22857 | 0.07938 | 0.02771 | 4/0 | 1/1 | 0/0 |
| 1 | 0.24430 | 0.10311 | 0.05164 | 4/0 | 1/1 | 0/0 |
| 2 | 0.23332 | 0.15246 | 0.06021 | 5/1 | 2/2 | 1/1 |
| 3 | 0.19253 | 0.15701 | 0.07253 | 5/1 | 2/2 | 0/0 |
| 5 | 0.16897 | 0.10618 | 0.09406 | 5/1 | 2/2 | 0/0 |

Each horizon has 15 validation events, not 15 independent physical sequences. At 2 s, false alerts/minute are 0, 0.05849 and 0.17547 respectively. The GBT median lead is 0.8 s for its one detected event. GBT raw/Platt Brier scores are 0.129466/0.040938; logistic raw/Platt are 0.612223/0.096531. Calibration is beneficial relative to each raw score but ranking remains inferior to covariance; the prior calibration-prevalence reference at 2 s was 0.0276077. Do not select any confirmatory model from these repeatedly inspected development results. No test access, no H1–H5 acceptance, no claim of generalization or deployment readiness. Artifact report inspected; predictions not independently recomputed in this session.
