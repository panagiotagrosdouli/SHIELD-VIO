# ROS 2 exploratory engineering validation

This is a prospective simulator engineering protocol, not an amendment to the
frozen paper experiment, not a held-out evaluation, and not a safety certification.

## Existing observed milestones

- Native ament build and installed ROS graph: run 49265175730, passed.
- Stereo navigation smoke: run 49264479045, passed one requested 1 m goal;
  0.9213519047544612 m independent displacement, 11 graph nodes, 460 moving
  command samples. No claim of multi-goal VIO performance.
- EuRoC MH_02_easy: artifact 16738996957, SQLite integrity check passed.
  Database SHA256 9e1204a7b3179e48e10eed8df944e9fbadb45d689d455f621d0202e03d258d38.
  150 stored nodes, 130 distinct neighbor, 20 global and 10 local spatial
  constraints. No completed optimized trajectory export; no validated ATE.
- OpenVINS artifact 16739338196: successful static initialization, IMU and
  image processing, no accepted odometry, no map, no mission. A compilation
  pass and a filter initialization are not a validated moving VIO estimator.

## Prospective paired matrix

Use appearance seeds 1729 (primary integration), 1730 and 1731 (development
replication). Seeds alter wall texture only; not independent physics seeds.
Each crosses clean/fault with baseline/SHIELD, all identical controller,
calibration, target sequence, obstacle schedule and independent scan guard.
Run all 12 arms via the matched mission workflow dispatch repeat_seeds=true.
No tuning on the replication results; retain failed arms. Report every seed,
not only successful runs. Do not combine time samples as independent trials.

## Engineering gates

| Endpoint | Required evidence |
|---|---|
| Fused VIO | Actual corrected OpenVINS odometry accepted; source counters; no fallback or truth input |
| Repeated navigation | All eight Nav2 goals with actual action success and independent pose stream |
| Loop closures | Intact database and actual distinct global constraints in each clean arm |
| Dynamic obstacle | Independent block link pose stream, at least 0.5 m observed y span |
| Fault delivery | Both cameras blank at 25–30 sim s; actual +0.12 rad/s IMU z bias at 55–65 sim s |
| Recovery | SHIELD hold during camera blackout and observed healthy resumed command before second fault; latency reported |
| Comparison | Both paired arms completed, >=90% time-supported errors and verified fault delivery |
| Accuracy | Initial rigid alignment without future fit or scale; position RMSE and supported duration |
| Safety | Report commanded motion during >0.5 m observed odometry error; no collision-free claim from this proxy |

Report completion, coverage, error, hold time and unsafe-motion proxy by arm
and seed. If an arm fails, suppress matched difference but retain diagnostics
and completion. Do not equate missing evidence with zero risk. Actual global
relocalization and collision contacts require distinct evidence. The
heuristic supervisor is not a calibrated probability. Even all engineering
gates passing does not establish statistical superiority, generalization, or
the frozen H1–H5 research claims. Those require the separate registered
predictor, calibration and held-out evaluation protocol.


## Candidate startup correction (2026-12-16)

The failed matched mission run [49267836542](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/49267836542) records no accepted fused odometry, no map frame, and no started mission in all four arms. Inspection of pinned upstream OpenVINS shows a plausible stationary startup deadlock: successful ZUPT updates return before the ordinary camera-update bookkeeping sets `timelastupdate`, while `initialized()` requires that bookkeeping. The ROS2 visualization/export gate now permits a genuine successful ZUPT-corrected state as well as an ordinary corrected state, without changing upstream initialization semantics elsewhere or injecting motion, truth or synthetic odometry. Stationary corrected output is not evidence of moving visual-inertial accuracy. Runtime confirmation remains required.

Next gate: inspect accepted corrected timestamps, map and Nav2 readiness in a new run, then evaluate the existing four-arm mission. Preserve any failed arms and the frozen research protocol. No claim promotion or held-out access.
