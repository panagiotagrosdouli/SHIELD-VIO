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
