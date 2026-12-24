# MH01 midpoint gyro diagnostic

Development run 51551730806, revision 779f314c1c790cf5ecaf024b562ea76c3e1a107b. CI 51551730786 and corrected bias regression CI 51552794366 passed. Both integrations evaluated identical 3604 accepted edges, no bias correction.

| Axis | Left endpoint RMSE deg | Midpoint RMSE deg |
|---|---:|---:|
|X|0.08897421287064718|0.08867363472482562|
|Y|0.0812954296333408|0.08035438281338454|
|Z|0.22354719878391852|0.22314001742531564|
|Total|0.2539659574024782|0.253202108421715|

Relative total RMSE reduction approximately 0.301%. Z mean remains -0.21856700997721784 deg with midpoint. This descriptive matched comparison does not establish statistical significance, trajectory improvement, or identified gyro bias. Integration quadrature alone does not explain most disagreement on this sequence. Keep estimator defaults unchanged; prioritize causal initialization and bias observability, validate on separate physical sequences. No confirmatory claims.
