# Directional motion evaluation with independent stereo

This diagnostic uses real archived Gazebo data. Each estimator's relative
SE(2) displacement is represented in its own initial body frame; the
reference is the Gazebo truth pose corrected to the calibrated IMU origin.
Each participating estimate is associated within 100 ms of the same nominal
timestamp. No trial truth is used to align an estimator or authorize motion.

| Run | Gate | Observed command interval (s) | Truth translation (m) | VIO vector error (m) | Stereo vector error (m) |
|---|---|---:|---:|---:|---:|
| [50627550483](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/50627550483) strict | FAIL | 2.001 | 0.159 | 0.0060 | 0.1197 |
| [50628567567](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/50628567567) bootstrap | PASS | 5.000 | 0.399 | 0.0499 | 0.1198 |
| [50632677562](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/50632677562) bootstrap + planning | PASS | 5.085 | 0.405 | 0.0640 | 0.0491 |

On the common, sparser map observation window:

| Run | Matched map timestamps | Window (s) | VIO vector error (m) | Stereo vector error (m) | Global map vector error (m) |
|---|---:|---:|---:|---:|---:|
| strict | 2 | 1.0 | 0.0136 | 0.0995 | 0.0995 |
| bootstrap | 5 | 4.1 | 0.0468 | 0.0357 | 0.1651 |
| bootstrap + planning | 5 | 4.0 | 0.0548 | 0.0035 | 0.0402 |

The strict abort shows a locally accurate OpenVINS displacement but
substantial lateral stereo error. In one successful bootstrap trial the
global map displacement differs substantially from both local odometry
streams; in the subsequent successful trial the stereo and map vectors
are closer to truth. These observations motivate separate local-motion
consensus and map-correction validation, not unconditional trust in one
stream or relaxation of the existing gate.

The three trials have different motion windows, sparse map associations,
and potentially different arrival timing. Their source map/world and
near spawn match, but they are not independent experimental seeds or
a causal comparison. Relative vector error is not absolute localization
accuracy. The strict run remains a failure; the offline workflow produces
diagnostics and does not change any original verdict.
