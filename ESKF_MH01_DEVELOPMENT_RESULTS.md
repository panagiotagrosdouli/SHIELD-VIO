# MH01 matched development replay

Source: https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/51403261256
Job: 158827912931. Completed successfully.
Baseline: d967b2a10fa4af78c7b875f53f4b4ea1f3f39b65
Candidate: d793162d643efa4873cde26f22d093216d795ac6

| Metric | Baseline | Candidate |
|---|---:|---:|
| ATE RMSE (m) | 759.3166455237631 | 753.9827683620287 |
| Translation RPE RMSE (m), delta 1 sample | 1.081107352948956 | 1.077185169366408 |
| Associated samples | 3638 | 3638 |
| Stereo PnP pose updates | 3601 | 3604 |

Relative ATE reduction: approximately 0.70%. Relative RPE reduction: approximately 0.36%.

Both runs used the same converted checksum-verified development source and CLI. Dependency manifests were recorded, not prospectively locked. Equal sample counts alone do not prove identical timestamp support. One physical sequence provides no independent-cluster confidence interval. The large residual ATE remains unresolved; no practical accuracy, statistical significance or safety claim is justified.

Next diagnostic priority: inspect trajectory scale and frame conventions, initialization, inertial propagation, visual relative-pose composition, covariance and innovation consistency. Compare visual-only, IMU-only and fused replay on matched support. Do not treat this result as authorization for internal-estimator predictor training or sealed test access. OpenVINS development corpus expansion remains a separate workstream.
