# MH01 signed rotation residuals

Development run 51545065669, revision 9d1fa777fed3a67af871b6cfd2678466f88c8c4c; CI 51545065603 passed. Evaluated 3560 edges. Right residual Log(R_ref^T R_est), reference current body tangent, degrees.

| Axis | Mean | RMSE |
|---|---:|---:|
|X|0.045514385583233424|0.08334161004073594|
|Y|-0.00311660224057538|0.04786304053501097|
|Z|0.0063290761255256735|0.044985667472946717|

X has the largest signed mean and RMSE. Sequential residuals are dependent; this is descriptive, not an independent-sample significance test. Do not subtract these ground-truth-derived means in the estimator. Investigate stereo pairing timestamp offsets, calibration, motion-dependent residuals and gyro consistency; validate any causal correction on separate physical sequences. No causal attribution or confirmatory claim.
