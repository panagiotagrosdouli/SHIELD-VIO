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


## Shutdown failure diagnosis (2026-12-16)

The 2026-12-14 [EuRoC stereo SLAM run](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/49267836506) and [Gazebo stereo SLAM run](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/49267836589) both emitted measurements but returned 124 during process-group shutdown. On EuRoC MH_02_easy, the logged database integrity check passed (149 stored nodes, 36 distinct global constraints); 130 shared source samples supported an exploratory position-aligned raw/optimized ATE RMSE of 0.13991/0.03411 m. Raw odometry source coverage was 77.86%, optimized graph source coverage 4.34%. On Gazebo, only five shared source samples (1.39% graph source coverage) were available. These are failed workflow diagnostics, not confirmatory accuracy or validated safety results.

The old shutdown check used only kill -0, which treats an unreaped zombie as present. The candidate distinguishes live members from zombie-only groups, logs any surviving live group before escalation and preserves the actual leader status. True forced shutdown remains failure 124. Whether zombies caused the prior failures is not established; rerun and inspect process evidence, database integrity and exported support. Do not waive shutdown or coverage gates.
