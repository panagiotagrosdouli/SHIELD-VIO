# MH01 accumulated stereo visual drift

Development-only run 51427935433, revision c6adfcc3d85b414d9fe127d8c383373982284c10; CI 51427935411 passed. 3560 evaluated of 3681 edges, 55 contiguous evaluated segments. Local translation RMSE 0.013355621652131224 m; rotation RMSE 0.10611505497065325 deg.

| Segment edges | Endpoint translation error (m) | Endpoint rotation error (deg) |
|---:|---:|---:|
|1716|18.56103067040375|96.25530992372083|
|1207|4.064029799353736|30.62144197463279|
|103|0.7979351587691654|3.82912475106183|
|77|0.4635733035122565|2.5570903227969195|

These are distinct segment endpoints, not a drift curve or global ATE. Missing and unmatched edges break chains. No claim of independent samples or identified causal bias. Small local errors do not establish reliable global visual odometry. Prioritize signed rotation residuals in consistent frames, time synchronization, and causal visual-inertial initialization; compare matched support before changing fusion weights. No ground truth used by estimator. No confirmatory or safety claims.
