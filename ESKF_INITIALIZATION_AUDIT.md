# ESKF initialization audit

The optional gravity alignment in run_synchronized_frames initializes at the first IMU timestamp but estimates attitude from a later prefix. Do not interpret outputs before the last prefix sample as causal. The default matched MH01 benchmark did not enable this option, so this issue does not explain its observed divergence.

Before enabling gravity alignment in predictor experiments, initialize at the final prefix timestamp, discard earlier output frames, and propagate only subsequent IMU intervals. Test timestamp support and prefix invariance. Compare variants on common post-initialization support.

Stationary initialization currently estimates attitude but leaves gyro bias unchanged. A stationary mean gyro estimate is a candidate, not an unconditional correction: verify stationarity and bias uncertainty, and distinguish slow physical rotation from bias. A single stationary orientation cannot identify all accelerometer bias components independently of tilt. Preserve existing defaults until matched development diagnostics are available.

No sealed test access, threshold selection or accuracy claim is authorized by this audit.
