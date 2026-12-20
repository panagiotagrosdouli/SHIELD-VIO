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

The first three trials have different motion windows, sparse map associations,
and potentially different arrival timing. Their source map/world and
near spawn match, but they are not independent experimental seeds or
a causal comparison. Relative vector error is not absolute localization
accuracy. The strict run remains a failure; the offline workflow produces
diagnostics and does not change any original verdict.

## First rejected map pair

In [50633827816](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/50633827816),
the fixed-transform position residual increased from 0.07291 to 0.30999 m
over 41.4–42.4 s simulation time. The offline residual reproduces the live
position and yaw rejection; all four streams have exact timestamp matches.

| Stream | Body-frame dx (m) | dy (m) | Relative vector error (m) |
|---|---:|---:|---:|
| Gazebo truth | 0.0800 | 0.0000 | 0.0000 |
| OpenVINS | 0.0847 | 0.0143 | 0.0150 |
| Independent stereo | 0.1080 | -0.0523 | 0.0594 |
| RTAB-Map global pose | 0.2941 | -0.2953 | 0.3647 |

The global pose jump dominates the observed relative error in this interval.
This does not establish its internal cause or justify bypassing the gate.
Over the whole aborted command interval (5.028 s; truth displacement
0.3982 m), VIO and stereo vector errors were 0.0516 and 0.0919 m.
The independent live stop monitor confirmed 39 stereo samples and 47 zero
command echoes, max stereo position range 0.000549 m. Command echo is not
actuator acknowledgement. The original moving verdict remains FAIL.

The diagnostic selects the previous recorded post-anchor map observation,
not necessarily the previous live accepted pair. It reports whether the
offline nearest-timestamp residual matches the recorded rejection; missing
first-rejection evidence is explicitly marked unavailable.
