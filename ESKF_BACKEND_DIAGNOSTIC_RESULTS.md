# MH01 backend diagnostic — exploratory development

Source: https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/51407008399 (job 158840975735), revision de1ff97733b4966ce7f662c963bcfb277692b07f. All three replays succeeded in one environment; 3638 associated samples each. Equal counts alone do not prove identical timestamp support.

| Backend | ATE RMSE m | RPE translation RMSE m (one sample) | Median NIS | NIS above chi-square(6) 95% | Median covariance condition number |
|---|---:|---:|---:|---:|---:|
| Standard | 753.982768 | 1.077185 | 98.118336 | 0.988624 | 28415.55 |
| Discrete Jacobian | 662.875268 | 0.991179 | 87.020032 | 0.966149 | 27941.90 |
| Correlation aware | 158.613553 | 0.415251 | 14.518961 | 0.577137 | 93730523.03 |

Correlation-aware ATE is approximately 79% lower than standard, but remains unacceptable for reliable navigation. NIS remains inconsistent with the ideal chi-square reference; temporal dependence and selection prevent interpreting exceedances as independent tests. The covariance condition number is substantially higher; investigate scaling, gauge directions, clone covariance and numerical conditioning before interpreting it as numerical failure. This comparison changes backend and relative measurement model together, not a factorial isolation of correlation effects. No confirmatory inference, backend selection, safety claim or sealed test access is authorized. Next: IMU-only and visual-only diagnostics, initialization and matched support, joint covariance audit.
