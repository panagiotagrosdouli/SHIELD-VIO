# MH01 visual versus gyro rotation audit

Development run 51548488403, revision e4492281e032331a1aa082c1b9293e6e2a6d3cf3; CI 51548488215 passed. 3604 matched accepted edges, zero skipped accepted edges. Raw gyro, left endpoint integration, no bias correction.

| Axis | Mean residual deg | RMSE deg |
|---|---:|---:|
|X|0.054374017320008856|0.08897421287064718|
|Y|-0.06450418747440487|0.0812954296333408|
|Z|-0.21859072223140127|0.22354719878391852|

Total rotation RMSE 0.2539659574024782 deg. Z contributes approximately 77.5% of squared residual magnitude. Residuals are relative sensor disagreement, not identified gyro bias. Visual drift, extrinsics, integration approximation and gyro bias may contribute. Support differs from ground-truth visual audit (3560 edges); do not subtract aggregate means across unmatched supports. Next verify synthetic noncommuting rotations and gyro CSV convention, compare midpoint integration and matched ground-truth support, then evaluate causal bias estimation on separate development sequences. No confirmatory or safety claims.
