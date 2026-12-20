# Stereo/VIO relative motion truth validation

The archived [repeatability run 50636101239](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/50636101239)
contains actual fresh OpenVINS and separately computed RTAB-Map stereo poses
over all three command intervals. The evaluator selects exact common
timestamps, rejects gaps over 250 ms, and computes relative local-body
motion for 1, 3 and 5 second windows. Truth is used only for offline
scoring, with a 50 ms nearest association and the calibrated IMU origin.
No live pose quality or arrival order is inferred from these archives.

| Repeat | Moving gate | 1 s windows | Median VIO error (m) | Median stereo error (m) | Median VIO–stereo discrepancy (m) |
|---|---|---:|---:|---:|---:|
| 1 | PASS | 80 | 0.0130 | 0.0241 | 0.0288 |
| 2 | PASS | 81 | 0.0123 | 0.0176 | 0.0220 |
| 3 | FAIL | 59 | 0.0084 | 0.0192 | 0.0196 |

| Repeat | 3 s windows | Median VIO error (m) | Median stereo error (m) | Median VIO–stereo discrepancy (m) |
|---|---:|---:|---:|---:|
| 1 | 40 | 0.0319 | 0.0251 | 0.0432 |
| 2 | 41 | 0.0339 | 0.0287 | 0.0388 |
| 3 | 19 | 0.0284 | 0.0232 | 0.0277 |

The failed third repeat had *lower* median local estimator disagreement
than either successful repeat. Thus local stereo/VIO agreement alone
does not establish map localization correctness or predict this gate
failure. The longer 3 s windows show different error ordering from the
1 s windows. Only repeat 2 had a complete exact 5 s window; no missing
window is replaced with zero. These correlated single-scene comparisons
do not establish superiority or calibration and must not be used to
bypass the existing fixed-map interlock.

The same tool can score an actual live stereo observer archive using its
recorded VIO and stereo endpoints separately. It validates residual
arithmetic and arrival ordering and reports mismatch of the two truth
intervals. A workflow dispatch may specify a completed live run ID.
No threshold, motion authority, original verdict or estimator is changed.

## Actual live stereo observer result

[50666105762](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/50666105762)
passed its live diagnostic with 1006 nontrivial stereo translation
windows, 515 matched pose pairs, and zero missing truth associations
among 1047 supported mission windows (including near-zero translation).
The original mission did not complete (0/8 goals).

| Window | Matched | Median VIO error (m) | Median stereo error (m) | Maximum VIO error (m) | Maximum stereo error (m) |
|---|---:|---:|---:|---:|---:|
| 1 s | 427 | 0.0155 | 0.0217 | 0.3104 | 0.3560 |
| 3 s | 350 | 0.0243 | 0.0722 | 0.6666 | 0.3269 |
| 5 s | 270 | 0.0249 | 0.1227 | 0.8799 | 0.2661 |

The maximum 5 s estimator discrepancy was 0.9486 m. The median VIO
error was smaller, but its maximum was larger. Tracking loss and
unsupported observations were explicitly excluded (129 stereo
lost/unsupported events); this is coverage-conditioned evidence.
The fault relay reported camera blackout, and the supervisor
entered HOLD_RELOCALIZE 25.09 simulation seconds after mission start
with zero visual features, applied zero velocity and fresh scan/map/sensor
checks. There is no evidence of subsequent recovery or completion.
The scoring workflow now includes this pinned live artifact by default.
