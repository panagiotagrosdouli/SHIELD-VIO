# Exploratory readiness and fixed reduced-signal pilot — 2026-12-12

## Verified evidence

PR #169 is merged. Materialization run 48946489128 passed; artifact 16605026556 SHA-256 `5d169dc6ac9567c4ff9e9e86b32c74471bc95174c6714248d3b0f815e1d3224d` was downloaded and independently hashed. Receipt SHA-256 `6d51d98bb85d8dc0edc43d105b57543c29ae6d79f2cb4a48c4956acf6d995627`. All 54 runs (18 per partition; six physical sequences), zero clean target mismatches, zero minimum review blockers. The original review remains training_authorized=false; this document registers a separate, narrow exploratory pilot scope only, requested by the repository owner. No confirmatory fitting or test access.

| Partition | Events | Positive 2 s | Negative 2 s | Excluded 2 s | Privileged condition-oracle AP |
|---|---:|---:|---:|---:|---:|
| Train | 15 | 600 | 16526 | 28396 | 0.04691 |
| Calibration | 14 | 560 | 18618 | 16102 | 0.03504 |
| Validation | 15 | 600 | 20516 | 18898 | 0.03452 |

All 44 events occur in degraded runs. Each partition has two event-positive physical sequences; repeated conditions and windows are dependent. Events now occur in noise, bias drift, scale factor and axis failure, but no clean event or camera-induced failure is demonstrated. H-COV-TRACE has full eligible support at 2 s; H-FEATURE, H-NIS and H-SURVIVAL have zero support in all three partitions. Missing inputs must not be interpreted as zero risk.

## Fixed pilot, not model selection

Before seeing pilot prediction results: run fixed H-COV-TRACE, covariance-only logistic and six-feature reduced logistic using only covariance trace/condition number and IMU norm/bias diagnostics, excluding timestamps, intervention metadata, ground truth, explicit event flags and unavailable visual/NIS signals. Full-timestamp preflight independently found 54 missing bias-change measurements in 120,816 rows, so this channel is omitted before any pilot prediction results are used; the six selected channels have zero missing values. No hyperparameter search. Existing logistic (1000 iterations, default learning rate and L2) fits on train; Platt fits on calibration only. All five horizons. Validation reports AUPRC, AUROC, Brier, NLL, calibration prevalence reference, per-sequence ranking and a finite calibration-derived threshold grid at 0.2 false alerts per eligible minute. Retain all outcomes, not a winning method. No sealed confirmatory model or H1–H5 claim. The exploratory threshold grid and existing eligible-time normalization differ from final exact search and non-warning exposure definition; reconcile the event metric protocol before confirmatory execution. The frozen full development registry still includes MH_01_easy; the strict fitting API remains unchanged. Add genuinely diverse development evidence, restore missing visual/NIS instrumentation and audit condition/schedule confounding before scientific generalization. The TUM-VI inventory, held-out tests, closed-loop utility and manuscript remain separate gated work.
