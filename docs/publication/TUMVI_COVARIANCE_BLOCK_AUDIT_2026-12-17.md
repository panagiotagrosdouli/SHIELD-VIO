# Dimensional covariance audit and matched visual stress response

The OpenVINS diagonal export is ordered q,p,v,bg,ba, each three error-state axes. The legacy sum of 15 variances combines incompatible physical units. It is an empirical score, not a physical covariance magnitude. Keep legacy results untouched; add separate block traces and dimensionless same-unit ratios. The matched nominal run is available only for offline controlled experiments and must not enter predictor features.

Independently recomputed from all four locally downloaded SHA-256-verified room1 archives, using the existing unique 12us camera-clock pairing. All 2688 states matched. The first 668 pre-fault state and covariance rows agreed. On [25,40)s nominal median block traces were attitude .000404157 rad², position .007678936 m², velocity .000308550 (m/s)², gyro bias .00000002276 (rad/s)² and acceleration bias .000034304 (m/s²)². Position constitutes 91.13% of the numerical sum of these medians, but this proportion depends on units and is NOT a physical variance share.

During [40,48)s, median of per-state ratios relative to the contemporaneous nominal control:

| Stress | Position | Velocity | Gyro bias | Accel bias | Legacy mixed sum |
|---|---:|---:|---:|---:|---:|
| Blackout | 1.3954 | 2.2798 | 1.0603 | 1.6511 | 1.4237 |
| Dim | 1.0027 | 1.0188 | 1.0119 | 1.0249 | 1.0035 |
| Blur | 1.1206 | 1.6876 | 1.0531 | 1.4553 | 1.1443 |

Velocity covariance responds much more strongly than the mixed sum for blackout and blur. After 53s, velocity ratios are near one while position ratios remain 1.4506 and 1.2901 respectively. This motivates testing separate physical-unit blocks and causal training-only normalization in future predictors, not selecting a feature or threshold based on this single parent. The nominal control itself has motion-dependent covariance; comparing only pre/post would confound motion. No complete V3 failure labels, detection recall, calibrated risk or recovery claim. The four-arm V3 pose-only audit 50032113381 found zero observed threshold exceedances across all four criteria; 65 absolute and 354 relative pose rows unsupported in each arm. Five additional nonpose criteria were not assessed. No held-out access or new fitting. Dedicated workflow reproduces the local covariance calculation.