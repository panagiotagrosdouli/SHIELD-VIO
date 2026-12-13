# MH_01_easy clean replay: blocked extension, 2026-12-13

## Verified negative result

Clean workflow [49150041847](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/49150041847), attempt 1, head `5f95fd5ecfccb71084fa20f631cbca88fa4283d1`, completed with failure at the timing audit. Acquisition, compilation and clean estimator execution succeeded. The audit correctly blocked all eight conditions at all five horizons.

Downloaded [artifact 16691956002](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/49150041847/artifacts/16691956002). Independently recomputed ZIP SHA-256 `a30a813052cad7e39c73b218488adbc1862bda6986f619b0809e2b3d07feddd5` and matched all three canonical CSV hashes against canonical_manifest.json. These verify archived bytes, not independent estimator execution.

| Quantity | Observed |
|---|---:|
| Canonical rows | 2784 |
| Complete / censored observability rows | 2461 / 323 |
| Associated trajectory samples | 2762 |
| SE(3)-aligned ATE RMSE (m) | 13097.523631635358 |
| One-sample translational RPE RMSE (m) | 19.129968914856157 |
| Final estimated position norm (m, estimator frame) | 40116.56171010761 |
| First / last canonical time (s from first IMU) | 44.905 / 184.055 |
| V3 failure events | 1 |
| Event onset / offset (s from first IMU) | 60.455 / 182.955 |
| Eligible rows per horizon (0.5, 1, 2, 3, 5 s) | 10 each |
| Eligible time span (all horizons, s) | 59.955–60.405 |
| Timing checks passed | 0 / 40 |

All shared conditions have zero post-episode eligible rows; the 60 s schedules also have zero pre-episode eligible rows at every horizon. The 65 s schedules have 10 pre-episode eligible rows at 0.5–3 s and one at 5 s. The state and sensor tail margins are not the cause. The clean trajectory has severe divergence under this exact configuration. The final position norm is not a ground-truth error measurement.

## Decision and next diagnostic

Do not move perturbations to exploit the observed failure event, relax V3 eligibility, drop the failed result, or repin the success-only extension gate to this failed run. Keep the 54-run exploratory corpus unchanged, retain this negative training-sequence artifact separately, and do not authorize degraded replay or fitting. The six-sequence design remains immutable; the 63-run target is blocked.

The earlier pinned MH01 smoke used a 40 s bag-start offset whereas this replay used zero and a reconstructed sensor-only bag. The different start and bag construction are confounded. A separately labeled, training-only diagnostic should compare original versus reconstructed sensor streams (message counts, timestamps and payload equivalence, including calibration and clock semantics), then a matched start-offset comparison using the pinned estimator and otherwise identical settings. Preserve the zero-start failure and report both successful and unsuccessful runs. Any changed execution protocol must be reviewed before using it for corpus extension; no claim that offset or reconstruction is the cause is supported yet.

No calibration, validation or held-out sequence was loaded by this diagnostic. This is not confirmatory evidence.
