# MH01 stereo-only relative-motion diagnostic

Development-only run 51413029470, job 158861895454, revision aeb4e09c51df6b8afa517e9c4d82a50c6aa3d7e7.

Total edges 3681; missing 77; accepted but unmatched 44; evaluated 3560 (0.9671284976908449). Translation RMSE 0.013355621652131224 m; rotation RMSE 0.10611505497065327 degrees. Errors are per evaluated adjacent-frame relative transform, not global trajectory ATE. Missing and unmatched edges are not assigned zero error. No claim about accumulated visual drift or independent samples.

Together with the offline IMU frame audit (65.42 degree initial reference tilt and gyro residual mean), these results motivate prioritizing causal initialization and fusion consistency rather than changing the stereo geometry without evidence. Next isolate accumulated visual trajectory error on contiguous accepted segments and evaluate causal initialization with matched support. No ground truth initialization, no confirmatory claims, no safety claims.
