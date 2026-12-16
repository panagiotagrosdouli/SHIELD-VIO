# Live VIO stationary startup repair candidate (2026-12-16)

## Evidence

Run [49267836542](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/49267836542), artifact [16743440375](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/49267836542/artifacts/16743440375), was inspected directly. All four arms have successful OpenVINS static initialization and repeated accepted ZUPT updates, yet no accepted VIO odometry; the clean-baseline adapter reports no received corrected, propagated or pose messages. RTAB-Map waits for /mission/odom and no map TF is created. Nav2 never starts its goals.

Pinned upstream OpenVINS revision 69488123ed9362dd44b6f28e7f4680abbff1442b: VioManager::initialized() requires is_initialized_vio and timelastupdate != -1. The accepted real-camera ZUPT branch returns before do_feature_propagate_update() reaches the normal assignment to timelastupdate. During stationary startup this prevents ROS2Visualizer::visualize() and visualize_odometry() from publishing the real initialized filter state. This is a source-supported candidate explanation, not a proven runtime repair.

## Change and scope

Patch exactly the real-camera accepted ZUPT branch to set timelastupdate only when it is still -1. Preserve all measurement checks, state and covariance, original feature-update bookkeeping, and the no-truth/no-fallback rule. Emit explicit zero-valued adapter counters and publisher counts so future diagnostics distinguish no messages from rejected messages. Remove stale TF errors once lookup succeeds; noninteractive incomplete missions return failure. Do not change fault timing, goals, controller, frozen paper protocol or held-out splits.

## Required validation

- Fresh pinned upstream build, exact patch anchors, unit tests.
- Run the existing four-arm matched simulator workflow (seed 1729). Verify actual corrected odometry received and accepted, valid estimated TF, map, lifecycle activation and independent motion.
- Verify all eight goals, loop constraints, fault delivery, recovery, supported error metrics and matching criteria according to EXPLORATORY_MISSION_VALIDATION.md. Retain all failed arms.
- Only after initial integration evidence, evaluate the registered appearance-seed replication; no tuning on replication results.
- Treat startup success as engineering evidence only, not estimator accuracy, protective efficacy or H1–H5 evidence. No predictor fitting, test access or confirmatory promotion in this change.

See issue #170 for the separate scientific evidence gates.