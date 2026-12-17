# Research update — 2026-12-17

Evidence audit on main a5b0fdc1898052574a87014e407bcdd9a2cda99a and candidate workflow logs. No new replay, fitting, held-out access or H1–H5 acceptance.

## Live mission blocker

[Run 49819070285](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/49819070285), job 153496189786, artifact 17014075017 (GitHub-reported ZIP SHA-256 6a95a01b43d15ccfe3e9fdcf0d4decfbf49a992a11497aac00eda9b3fe9126a7). Logs inspected, ZIP not independently downloaded.

- Corrected odometry is accepted in all four arms; no ground truth used by adapter.
- Clean baseline, clean shield and fault shield: no mission start, one graph node, mapping gate false.
- Fault baseline: 1/8 goals, 3406 accepted corrected states, 168 stored nodes, 16 unique global constraints, 5.528 m initial-aligned odometry RMSE, 101.803 s commanded motion above 0.5 m error, camera and gyro fault delivery verified.
- Matched comparison undefined; no safety efficacy or recovery claim.

The startup bottleneck has shifted from state export to Nav2 lifecycle activation in three arms. The explicit `last_readiness` records show map_ready=true, action_server=true, tf=true, fault_relay=1, and positive clock in all three failures, but lifecycle_active=false. The controller was active; behavior_server, bt_navigator, velocity_smoother and collision_monitor remained inactive; planner was inactive in the fault-shield arm only. The one-node map is a consequence/diagnostic, not the failed startup predicate. A plausible but unverified contributor is starting the lifecycle manager before Gazebo clock and map TF are ready. Inspect per-arm Nav2 logs and test staged startup without bypassing lifecycle or collision-monitor gates. Do not waive coverage gates, inject truth/wheel odometry into a VIO arm, or force movement without an independently verified startup safety design. Preserve all failed arms. PRs #216/#217 overlap; review separately, do not merge on unit CI alone.

## Literature update and comparison design

| Primary source | Relevance | Required comparison |
|---|---|---|
| [Daftry et al., IROS 2016](https://arxiv.org/abs/1607.08665) | Learned introspective perception | Distinguish perception errors from persistent future VIO failure |
| [Rabiee and Biswas, IV-SLAM](https://proceedings.mlr.press/v155/rabiee21a.html) | Context-sensitive feature uncertainty in SLAM | Separate estimator adaptation from external warning |
| [Gaus et al., SUPER](https://arxiv.org/abs/2512.14189) | Sensitivity/conditioning/residual-based VIO risk; close prior art | Pin exact paper revision and code, reproduce if feasible; label approximation explicitly |
| [Lanegger et al., 2026 preprint](https://arxiv.org/abs/2608.10623) | Velocity spectral power/entropy for estimator health across sensor modalities | Test causal velocity-spectrum reference on identical valid support; not a direct reproduction |
| [RISE-VIO, Sensors 2026](https://doi.org/10.3390/s26082305) | Observability-gated initialization and robust visual pose estimation | Relevant to internal ESKF diagnosis, not evidence of future-event forecasting |
| [Zhu et al., 2026 preprint](https://arxiv.org/abs/2609.18628) | CERBERUS failure-centric stress benchmark | Consider sensor drift, calibration errors and dynamic occlusion; preserve frozen splits |

This is a focused primary-source abstract/available-text review, not a systematic literature review. SUPER revision-specific numerical claims require direct verification; do not claim first VIO risk monitor. No prior-art performance figures are directly comparable across label, horizon and split definitions.

## New exploratory baseline implementation

The causal velocity-spectrum helper computes mean-centered 3-axis AC power and normalized spectral entropy on a fixed trailing 32-sample window, only if all samples are valid and timestamp spacings lie within 5% of the median. No interpolation, future access, training or probability interpretation. Missing outputs are NaN with explicit availability mask. The helper is inspired by spectral monitoring, not a reproduction of Lanegger et al. It is not yet wired to canonical real velocity telemetry. Register exact source/frame/unit, rate and window duration before use; evaluate common support and missingness, then fit thresholds on development data only. Keep this exploratory addition out of the frozen confirmatory protocol until reviewed.

## Remaining acceptance gates

1. Reconcile V2/V3 labels and corrected event scorer without editing prior evidence.
2. Finish registered development coverage and visual/innovation telemetry; inspect event concentration and source timestamps.
3. Review model fit eligibility; compare fixed covariance, heuristic, logistic, tree and prior-art references; select only on validation.
4. Verify official TUM-VI archive bytes/calibration, freeze sequence/family split, seal model; do not open held-out data before authorization.
5. Execute registered independent test units, grouped inference, calibration and shifts; report null/negative findings.
6. Complete paired closed-loop navigation and recovery with actual map/goal evidence; no physical safety claim.
7. Generate final tables and figures from hashed artifacts; update manuscript and release only after gates pass.

See issue #170. The draft manuscript is not a submission-ready paper.
