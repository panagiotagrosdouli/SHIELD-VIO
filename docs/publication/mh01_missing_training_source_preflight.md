# MH_01_easy missing training sequence source preflight

The frozen development split has seven physical sequences; the verified 54-run stereo corpus covers six. MH_01_easy is already registered as train in public_dataset_splits.yaml but absent from euroc_development_sources.yaml and the timing-audited six-sequence design. Do not edit the existing design or reinterpret the 54-run result.

This independent preflight uses exactly the previously pinned MH_01_easy ROS1 mirror and OpenVINS revision from openvins_euroc_smoke_v1.yaml. It verifies the complete source bag SHA-256, converts the stereo and IMU streams using the existing converter, and attempts the same strictly paired sensor-only ROS1 reconstruction as the six-sequence study. Any timestamp mismatch or missing camera must fail closed; no new exceptions are authorized. Ground truth is offline only and never included in the replay bag.

Acceptance: CI and the real preflight must pass; inspect the source, conversion, and stereo bag receipts. Then predeclare a separate clean replay and timing audit against the original shared episode schedules before adding degraded runs. The seven-sequence corpus is not complete until the verified new canonical artifacts and exact identities are materialized. No fitting, changes to frozen splits, held-out access, or confirmatory source identity claims.
