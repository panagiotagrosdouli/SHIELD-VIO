# Moving recovery evidence diagnostic

The new workflow runs after any completed moving pilot, regardless of pass or
failure, and can be dispatched against a historical artifact. It generates
JSON metrics, a CSV of common-time relative displacements, and a PNG showing
Gazebo truth, OpenVINS, RTAB-Map and the existing 0.15 m disagreement gate.
The diagnostic never changes the original experiment's PASS/FAIL decision.
It uses simulator truth only offline. Endpoint displacement is measured
between command start and stop with 100 ms maximum timestamp association;
the plotted series instead uses the first common map observation as origin
for all three sources. ZUPT log counts cover the complete fresh process log,
not solely the motion interval. Missing motion or data produces explicit
missing-evidence diagnostics, not invented zeros.

Actual archived failure (run 50624305472):

| Metric | Value |
| --- | ---: |
| Motion duration | 3.023 s |
| Gazebo truth displacement | 0.241544 m |
| OpenVINS displacement | 0.003493 m |
| OpenVINS / truth displacement ratio | 0.014462 |
| Maximum independent map/VIO disagreement | 0.258955 m |
| Common-map observations during motion | 3 |
| Accepted ZUPT messages in fresh process log | 2181 |

The observed displacement ratio (1.45%) supports the earlier false-stationary
hypothesis. It does not establish that ZUPT was the sole source of error.
The strict-disparity and startup-only ZUPT variants are separate exploratory
experiments, and require their own independent motion evidence.

## Strict-disparity follow-up (run 50625894559)

The 0.02 px fresh ZUPT trial correctly recovered approximately the translation
magnitude, but did NOT pass the moving gate. Actual motion lasted 2.002 s;
Gazebo displacement was 0.158648 m, and OpenVINS estimated 0.164695 m
(103.81% of truth magnitude). The maximum RTAB-Map/VIO disagreement was
0.175512 m, exceeding the unchanged 0.15 m gate. The original source map hash
was verified, and its mapping-session gauge was applied offline: at two
common moving observations, maximum absolute RTAB-Map truth error was
0.361551 m and maximum aligned VIO truth error 0.200549 m. These small-sample
engineering results suggest RTAB-Map localization variation contributes to
this stop; displacement magnitude alone does not establish trajectory accuracy.

The next replicated strict trial passively records the independent stereo
odometry stream before map corrections, allowing separation of local stereo
motion from global map corrections. The controller, motion authorization,
thresholds and estimator settings are unchanged. The diagnostic workflow
now checks the original map hash and reports both estimators' independent
truth errors and stereo relative displacement when available. No ground truth
enters runtime. The bootstrap-only trial remains independent and ongoing.
