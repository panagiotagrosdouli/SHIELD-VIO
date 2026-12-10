# SHIELD-VIO Master Progress

**Snapshot:** 2026-11-24 (UTC)  
**Audited base:** `main` includes PR #128 posterior-pose lifecycle fix `5c20a9f59de82085660dee029950dbe0521c216b`  
**Purpose:** Track implementation and evidence without treating planned work, unit tests, synthetic runs, or an in-progress workflow as real benchmark validation.

## Status key

- **GREEN** — implemented and verified against its stated acceptance criteria.
- **YELLOW** — partially implemented, under execution, or awaiting required validation.
- **RED** — an observed failure or blocker prevents acceptance.
- **WHITE** — not started or no implementation/evidence found in the current audit.

## Current repository evidence

| Evidence | State at snapshot |
|---|---|
| Main CI evidence | **GREEN on candidate heads:** PR #128 CI [45487903577](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/45487903577), development replay [45487903630](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/45487903630), and paired EuRoC [45487903596](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/45487903596) passed. PR #127 CI [45484468484](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/45484468484) and paired benchmark [45484468486](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/45484468486) also passed. Earlier PR #124 CI [45421082731](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/45421082731) and paired benchmark [45421082348](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/45421082348) also passed. Earlier evidence: CI runs [45386831620](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/45386831620), [45387125611](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/45387125611), and [45387445677](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/45387445677), [45388990757](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/45388990757) passed. The last candidate also passed the real EuRoC workflow before squash-merge `d1e1306`. |
| Real EuRoC paired benchmark | **RED for estimator accuracy / GREEN for execution:** latest paired run [45487903596](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/45487903596) uploaded artifact `shield-vio-real-euroc-mh01-paired` (ID `14965812720`; SHA-256 `e17ebdecd89321979bb36ed0f3533bbd0c0c92967227c602bd823a90dff5d169`). After the posterior-pose lifecycle fix, default stereo ATE/RPE are 759.32/1.081 m (NIS median 97.65; 98.81% above the descriptive 95% reference). The 5× standard-deviation replay worsened to 4,859.95/5.016 m (NIS median 120.02). Both remain divergent; accuracy stays **RED**. See PRs #127–#128 below. |
| PR #105 | **Integrated:** merged to `main` at `7559dd5`; its CI run [45380153039](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/45380153039) passed. It adds canonical held-out probability evaluation and explicitly limits the result to non-confirmatory probability metrics. |
| PR #104 | **Integrated:** squash-merged as `0946e069`; CI [45382473614](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/45382473614) and pinned OpenVINS `MH_01_easy` replay [45382473608](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/45382473608) passed. Artifact `14915278229` (SHA-256 `366b13ee50c001bbda6999eaba9668e9a41ef94e6cbd67c06554e4978c7330cb`) records the headless patch digest, 138 s replay and 0.09214 m ATE RMSE. This is one non-confirmatory sequence smoke; primary failure labels have 0 events and 0 positive windows at all tested horizons, so detector discrimination is undefined. |
| Synthetic seed provenance | PR #108 merged as `584874f`; CI [45385915303](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/45385915303) passed. Reports now read the actual seed, with seed-42 and invalid-type regression coverage. |
| Synthetic experiment runner | PR #112 merged as `e760a04`; full CI [45388990757](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/45388990757) passed. Runner now has typed configuration, validated numeric bounds, a reproducibility manifest, summary/report/plots, synthetic-only claim boundary, and artifact tests. |
| OpenVINS runtime regression coverage | PR #110 merged as `44dec65`; CI [45386831620](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/45386831620) passed. PR #111 merged as `2ecf1b6`; CI [45387125611](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/45387125611) passed, including ROS setup-before-nounset guard. |
| Existing artifacts | `docs/publication/evidence/euroc_mh01_smoke_v1.json`; inspect its provenance and scope before using it as evidence. |
| Repository shape | Existing Python estimator, experiment, evaluation, dataset, and test packages; no ROS 2 package, Dockerfile, or complete manuscript source was present in the audited main tree. |


## Earlier EuRoC ESKF diagnostic — run 45380153306

The `mh01-paired` job completed successfully, including checksum-verified download, estimator runs, independent upstream `evo` evaluation, public-data smoke gate, and artifact upload. Successful execution is not successful estimator validation:

- IMU-only ESKF: ATE RMSE **69,371.62 m**, translational RPE RMSE **71.68 m** (one-sample delta).
- ESKF plus monocular relative-rotation updates: ATE RMSE **76,633.96 m**, translational RPE RMSE **80.26 m**; this is 10.47% worse ATE and 11.98% worse RPE than the baseline.
- The smoke predictor had **10 eligible windows, all positive and 0 negative**, so AUROC/AUPRC are undefined. The calibrated logistic event metric missed its sole event; raw logistic detected it with 0.45 s lead. The gate correctly marks the result `PUBLIC_DATASET_SMOKE`, `confirmatory: false`, `SINGLE_CLASS_POSITIVE`.
- Stationary-IMU gravity alignment was rejected because its observed initialization window violated stationarity prerequisites; no corrected result was reported.
- The source receipt is for a mirrored ROS bag and pinned OpenVINS calibration/GT exports, and explicitly says confirmatory identity with the current ETH archive is not established.

**Disposition:** preserve the artifact as a failure/diagnostic result. Do not tune or relabel it as a benchmark success. Investigate unit/frame conventions, IMU propagation and bias initialization against independent known-motion checks, then rerun the same training-split sequence with a predeclared diagnostic protocol before proceeding to other sequences.

## OpenVINS headless replay findings — run 45382473608

The previously observed process exit 134 and `LibraryUnloadException` for `libimage_transport_plugins.so` were not reproduced after patching pinned `ROS1Visualizer.cpp` to avoid constructing its three unused visualization publishers. The pinned serial estimator built and replayed checksum-verified EuRoC `MH_01_easy` for 138 s without passing ground truth to the estimator.

- Trajectory export: 2,761 associated samples; ATE RMSE **0.09214 m**; translational RPE RMSE **0.01628 m** at one-sample delta.
- Primary observables are ready for label construction; 2,741 samples have complete observability and 42 are censored. The frozen primary failure definition yields **0 events** and **0 positive windows** for horizons 0.5–5 s, including 0/2,701 positive windows at 2 s. Discrimination is undefined.
- The run remains `PUBLIC_DATASET_DEVELOPMENT`, `confirmatory: false`; performance and prediction quality are not established.

**Disposition:** the headless transport fix is runtime-verified for this pinned serial run. Generalization to other OpenVINS modes/versions is untested. Preserve the artifact and do not describe this sequence as predictor validation.

## EuRoC accuracy audit — run 45387445711

The paired workflow reran both ESKF configurations, independent `evo` evaluation, V2 label construction, and the public smoke gate. It uploaded artifact `14916768372` (SHA-256 `86b0a696d2e352c6b587f259ad119b9ed81ed745fd2bc5b112a3a43bf95062dd`).

- EuRoC `MH_01_easy` ground-truth path length: **80.63 m**.
- IMU-only ESKF: ATE RMSE **69,371.62 m**, ratio **860.41×** path length; translational RPE **71.68 m**.
- ESKF plus monocular relative-rotation updates: ATE RMSE **76,633.96 m**, ratio **950.48×**; translational RPE **80.26 m**.
- Both receive a coarse catastrophic-drift warning. This is a diagnostic only, not a scientific pass/fail threshold. The available ground truth starts 1.075 s after the estimator stream; over the first 4.0 s after GT coverage begins, the IMU-only estimate travels 200.5 m while GT travels 0.319 m, and estimated speed reaches 83.1 m/s. This documents rapid divergence, but does not identify its cause.
- Smoke gate: 10 eligible windows, 10 positive, 0 negative. The gate passes pipeline integrity but discrimination remains undefined; evidence is `PUBLIC_DATASET_SMOKE`, `confirmatory: false`.

**Code-path finding (hypothesis, not yet confirmed):** the ESKF starts with identity attitude and zero biases unless stationary-IMU gravity alignment is explicitly requested; propagation applies `R @ accel + gravity`. The IMU-only run has no visual updates to estimate biases, and its stationary 100-sample initialization window was rejected. This setup can leak gravity into world-frame acceleration if the initial attitude is not aligned. The output supports rapid divergence, but the exact cause still requires raw IMU/frame checks and an independent initialization experiment.

**Disposition:** retain the severe drift as a RED estimator-accuracy finding. Do not tune on held-out sequences; diagnose frame, unit, initialization, and propagation conventions on predeclared training data before scaling the benchmark.

## Workstream status and acceptance gates

| Workstream | Status | Current implementation / evidence | Remaining acceptance criteria |
|---|---|---|---|
| Repository, PR, and CI audit | YELLOW | PRs #104–#117 and #119–#128 are integrated; #118 was closed unmerged after the then-current converter failed to export cam1. PR #123 CI [45418359701](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/45418359701), development replay [45418359699](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/45418359699), and paired EuRoC [45418360673](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/45418360673) passed. | Review inactive branches/workflows and audit remaining artifacts; keep this record current. |
| CI/CD and regression suite | YELLOW | Main CI run [45396057574](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/45396057574) passed after PR #113 merge. Tracker commit CI [45396135430](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/45396135430) also passed Ruff, pytest, deterministic synthetic regression, and end-to-end checks. PR #115 candidate CI [45398814742](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/45398814742) and paired EuRoC run [45398814585](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/45398814585) passed; main push CI run [45400097960](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/45400097960) passed on the tracker commit. | Run full required checks on the final release candidate, inspect failures instead of suppressing them, and confirm all required workflows pass on the release commit. |
| VIO estimation backend | YELLOW | Research implementations exist for feature tracking, IMU preintegration, a 15-state ESKF, calibration/stereo geometry, trajectory output, and loop closure, with numerical/unit tests. README correctly calls these research prototypes. | Independently validate coordinate/quaternion conventions, Jacobians and covariance consistency; exercise complete calibrated camera–IMU synchronization, initialization/recovery, stereo and monocular pipelines; document limitations with measured evidence. |
| EuRoC benchmark | RED | One checksum-pinned mirrored `MH_01_easy` stereo paired smoke completed. Monocular and stereo ESKF variants diverge catastrophically; stereo reduced ATE by about 98.94% versus rotation-only but still has 809.79 m ATE (~10× GT path). PR #124 records median innovation NIS 80.41, extreme trajectory speed, and ill-conditioned covariance. OpenVINS has a separate successful 138 s smoke. All are non-confirmatory and only one sequence is tested. | Diagnose ESKF failure on development data; verify source identity; execute all 11 registered sequences under the frozen split; inspect outcomes and runtime; report grouped uncertainty. |
| TUM-VI benchmark | WHITE | Dataset adapter/stream infrastructure is mentioned in existing documentation; no complete official sequence/checksum registry or executed benchmark evidence found in this audit. | Freeze official inventory, calibration/fisheye handling, partial-ground-truth rules, and shifted-test protocol before evaluating; run and report required sequences with censored/missing GT handled explicitly. |
| OpenVINS comparison | YELLOW | Pinned headless serial replay and V2 artifact pipeline pass for `MH_01_easy`; PR #104 records the fix. Artifact reports 0.09214 m ATE RMSE, but primary failure labels contain no events, so prediction discrimination is undefined. | Compare matched estimator inputs/conventions and assess additional EuRoC sequences; validate trajectory/covariance exports and cross-mode/version behavior. Keep failed runs visible. |
| Failure prediction models | YELLOW | Causal health features, failure targets, split/leakage guards, rules/logistic infrastructure, and frozen predictor/canonical evaluation code exist. | Implement and fairly compare required tree and temporal models where data volume supports them; evaluate all horizons; prove sequence/preprocessing isolation and seal models before held-out scoring. |
| Calibration and uncertainty | YELLOW | Calibration metrics, Platt/frozen predictor elements, conformal bounds and canonical held-out probability evaluation exist. | Verify independent calibration/test partitions; report Brier, NLL, ECE/MCE, reliability, risk–coverage and OOD outcomes; implement/justify temperature and isotonic comparisons; preserve the 0.2 false-alarm/min operating point where protocol requires it. |
| Synthetic experiment reporting | GREEN for reproducible diagnostic outputs | PR #112 adds typed scenario configuration, deterministic run summaries, provenance manifest, report, plots, bounds checking, and artifact tests; CI run [45388990757](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/45388990757) passed. Output remains synthetic-only evidence. | Use paired, predefined-severity scenarios with seeds and compare nominal/degraded metrics; do not use synthetic results as real estimator validation. |
| Navigation shield | YELLOW | Stateful warning/slowdown/hold/halt/relocalization and recovery policy components have unit/closed-loop synthetic evidence. | Couple decisions to estimator failure outcomes; quantify risk reduction, false interventions and recovery success on matched sequences; validate state-machine transitions and conservative fallbacks; avoid unsupported formal guarantees. |
| Ablations | WHITE | No verified full ablation matrix or matched results located. | Retrain each specified ablation with the same development protocol and compare on identical held-out sequences, conditions and seeds. |
| ROS 2 and simulation | WHITE | No ROS 2 package or Dockerfile was present in the audited main tree. | Implement and test camera/IMU subscriptions, odometry/risk/diagnostic/shield publishers, launch/config/RViz, playback, supported simulator scenarios, ROS integration tests, and pinned reproducible container instructions. |
| Statistical analysis | YELLOW | Grouped statistics and metric aggregation modules/tests exist. | Verify physical-sequence aggregation, grouped bootstrap CIs, paired tests/effect sizes, multiplicity correction, sensitivity analysis, and explicit missing/censored handling on actual benchmark outputs. |
| Scientific manuscript | YELLOW | Paper outline, scope, abstract, contribution notes, related-work notes, and BibTeX exist. | Complete English manuscript and figures/tables from observed evidence; verify every citation and claim; compile LaTeX/PDF; state limitations and unresolved results. |
| Release and reproducibility | WHITE | Research prototype documentation, configs, workflows, and partial reproducibility notes exist. | Satisfy benchmark/CI/paper gates, then version a release or clearly labeled prerelease with environment, manifests, data instructions, changelog, citation and license review. |

## Immediate execution queue

1. Diagnose remaining stereo drift, including camera distortion handling, visual measurement covariance/correlation, and predeclared known-motion checks.
2. Extend EuRoC execution across the frozen 11-sequence registry after the estimator is stable; preserve all failed outcomes.
3. Freeze TUM-VI inventory/checksums and shifted-test rules before evaluating any sequence.
4. Implement and fairly compare the remaining prediction, calibration, robustness, and shield variants on valid development/test partitions.
5. Build ROS 2 integration, matched ablations, sequence-level statistics, the manuscript, and release artifacts only from observed evidence.
6. Record CI on each final candidate and keep benchmark status synchronized with artifacts.

## Decision rule

A workstream moves to **GREEN** only when implementation, tests or experimental artifacts, provenance, and its stated acceptance criteria agree. A successful CI run does not verify real-dataset performance, OpenVINS runtime behavior, cross-dataset generalization, safety benefit, or publication claims. No benchmark value, citation, significance result, or formal safety claim may be inferred from this tracker.

## Stationary IMU directional-dispersion candidate (2026-11-24)

**YELLOW — merged as PR #113 at `ff45791637710120b4a89666c292ed7ea8715f46`; implementation, regression tests, CI, and development replay have been verified.** The vector RMS dispersion check rejects constant-magnitude directional variation, and the near-zero mean guard prevents invalid gravity normalization. CI [45395274245](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/45395274245) passed. Development MH_02_easy run [45395274172](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/45395274172) and paired MH_01_easy run [45395274116](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/45395274116) completed. In MH_01_easy the 100-sample startup window was rejected as nonstationary; no gravity-aligned trajectory was generated. The default estimator still has catastrophic drift (ATE 69,371.62 m against an 80.63 m GT path); this guard does not resolve it. Keep EuRoC estimator accuracy RED and continue development-only diagnosis.

## Live GitHub verification — 2026-11-24

- **PR #114 merged:** squash commit `9d846d4fdeb847d7b9d727a1d4014c7439d53f8f`. CI run [45393123639](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/45393123639) passed Ruff, pytest, deterministic synthetic benchmark, and end-to-end benchmark regression gate. The change rejects non-binary/non-finite calibration labels before integer conversion. This validates the integrity fix; it does not change the frozen evaluation protocol.
- **PR #113 merged:** squash commit `ff45791637710120b4a89666c292ed7ea8715f46` after rebasing its implementation onto `main` commit `81f24ec`. CI [45395274245](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/45395274245) passed Ruff, pytest, deterministic synthetic benchmark, and end-to-end regression. Development replay [45395274172](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/45395274172) completed; artifact `14920162832` (SHA-256 `e25bf7297a845132df6350a685d1842a6c46c332d315fc284d35969264d0627e`) reports MH_02_easy ATE RMSE 33,570.27 m and RPE translation RMSE 44.98 m, with 10/10 positive windows at all horizons.
- The rebased real paired EuRoC run [45395274116](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/45395274116) completed successfully and uploaded artifact `14919604871` (SHA-256 `b4bbe5d9d9fa8cf6b510cb462b6450740d165bf7404f4ca44025797141ea7c14`). For MH_01_easy, IMU-only ATE RMSE is 69,371.62 m and monocular rotation ATE is 76,633.96 m (GT path 80.63 m); the 100-sample gravity initialization is rejected as nonstationary. This validates pipeline behavior, not estimator accuracy or a fix for divergence. The smoke labels have 10 eligible, all-positive windows at each horizon; AUROC/AUPRC remain undefined.
- **ESKF accuracy remains RED.** Source inspection confirms the default backend starts with identity attitude and zero biases and propagates (R a + g); the development workflow's first-window stationary initializer rejects this sequence. This is consistent with gravity leakage as a hypothesis, but does not establish the root cause. Continue frame/unit/initialization/propagation diagnosis on development data; do not claim the stationarity guard resolves the drift.


## Position-aligned attitude diagnostic — run 45398814585

PR #115 was squash-merged as `bd958b9a2861f9c98888f680276255ff255beaa8` after candidate CI [45398814742](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/45398814742) and the real paired EuRoC run [45398814585](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/45398814585) passed. The paired artifact is `14922008885` (SHA-256 `5dc6827065ff87f35ecc7fbb6fa1b83ddaa7fd5f589482d5602dbc3fc21e88b8`). The audit paired 3,639 samples and applied one global position-derived rotation to each estimated attitude sequence:

| Run | Median attitude error | First 5 s median | 95th percentile |
|---|---:|---:|---:|
| IMU-only | 123.28° | 121.04° | 173.88° |
| OpenCV rotation | 157.96° | 103.05° | 176.44° |

The report is explicitly non-confirmatory and ground truth is used only post-hoc. Large residual attitude error remains after a single position-derived global rotation; this is a diagnostic association, not proof that attitude initialization caused trajectory divergence. ESKF accuracy remains **RED**. Next development-only checks should inspect timestamped raw IMU/ground-truth frame conventions and short-window attitude propagation with independently verified initialization before changing estimator behavior.
Supplemental post-hoc analysis of the same artifact compares relative rotations from the first paired sample, which removes one constant world-frame attitude offset. First-5-s interval median error is 11.66° for IMU-only and 8.46° for OpenCV rotation; over the full sequence, medians are 113.85° and 108.17° (95th percentiles 171.05° and 164.94°). The first paired estimator orientation is identity; the ground-truth body-down direction is tilted 65.42° from the estimator's assumed body-down direction. This supports testing gravity/frame initialization as a candidate cause, but remains post-hoc and depends on matching the EuRoC body/IMU frame convention. The initial absolute quaternion discrepancy includes arbitrary world-frame yaw and should not be interpreted as a pure tilt error.

**Alignment caveat:** the earlier position-aligned attitude residual fits one rotation using the entire trajectory. Given the enormous translational divergence, that rotation is not a trustworthy estimate of the true fixed world-frame transform; treat those absolute residuals as descriptive only. Relative-rotation errors are the better diagnostic signal here, and raw IMU/ground-truth frame consistency still needs independent verification before any estimator change.


## Raw IMU, initialization, and gyro-bias diagnostics — PRs #116–#122 (2026-11-24)

- **PR #116** merged as `092ad080b9bdb5725fb418ef076c2bfa14b63a5a`. The post-hoc raw IMU/GT audit found the direct quaternion direction and positive gravity convention best match a smoothed position-derived acceleration reference (RMSE 0.7150 m/s², versus 9.7467 and 11.3165 m/s² for the compared alternatives). This is convention evidence, not independent sensor calibration.
- **PR #117** merged as `79d230e2bd35679c968f02d4854f3bdf3514c32b`. Startup windows of 10, 20, 50, 100, 200, and 400 IMU samples were all rejected as nonstationary by the existing guard; no threshold was loosened.
- **PR #118** was closed unmerged. Its stereo-PnP paired run [45404947860](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/45404947860) stopped because that version of the portable converter exported cam0 and IMU only. PR #123 later showed the pinned checksum-verified mirror itself contains cam1; the converter had simply discarded it. PR #118 produced no stereo estimator result.
- **PR #119** merged as `ee1e53202fda00686244686a9c362ffef5a02fdc`. GT attitude initialization alone reduced ATE from 68,322.9 m to 52,401.3 m (23%), leaving catastrophic drift.
- **PR #120** merged as `83852d789b46370eb6eac20a57c7317b929404a6`. Direct body-rate convention RMSE was 0.05241 rad/s versus 0.28813 rad/s for reversed orientation. The post-hoc GT-derived mean gyro residual was [-0.00320, 0.02130, 0.07839] rad/s; differentiation/frame effects prevent interpreting it as calibrated sensor bias.
- **PR #121** merged as `e28dffbf6d4c61f9292e8d35fb242f81ebde33fb`. Oracle GT attitude plus GT-derived bias reduced ATE to 2,088.1 m and RPE to 0.2256 m/sample, but remained far from useful navigation accuracy. This leaks GT and is only an upper-bound diagnostic.
- **PR #122** merged as `fe603e06c38eabb11d85e3af4d5a66e58f616126`. CI, development replay, and paired MH_01_easy workflow all passed. Artifact `14931240767`, SHA-256 `93e393dd2e99dadbe59ae2d0f9df21967da572b44228ebfcb82af77b19ccf9e0`. With OpenCV rotation updates, default prior gave ATE/RPE 76,633.96/80.2610 m. Initial gyro-bias standard deviations 0.05, 0.1, and 0.2 rad/s gave ATE/RPE 78,986.09/82.7250, 81,830.25/85.5831, and 76,534.06/81.0385 m, respectively. The largest prior changed ATE by only -0.13% while worsening RPE by about 0.97%; none repaired the failure. Estimated median bias vectors ([0.00195, 0.00548, 0.02730], [0.00867, -0.00889, 0.03969], and [0.01807, -0.02597, 0.05392] rad/s) do not converge to the post-hoc GT-derived residual. This is a non-confirmatory sensitivity result; GT was used only for trajectory evaluation.

**Updated diagnosis:** frame direction, acceleration units, and gravity sign are broadly consistent with the audit reference. Attitude-only oracle initialization helps modestly; the gyro-bias prior sweep does not. Oracle attitude plus bias greatly reduces drift but remains catastrophically inaccurate. A likely remaining structural limitation is that the current backend is not full metric visual-inertial odometry: monocular updates provide rotation constraints, not translation/scale. Stereo metric updates now reduce errors substantially, but accuracy remains **RED**; the cause of the remaining drift needs calibrated residual/covariance review and repeat runs on additional stereo sequences.


## Stereo-PnP replay enabled — PR #123 (2026-11-24)

PR #123 merged as `79befa5aa152264429e385bf71ea773b2d73caf1`. It updates the rosbag converter to preserve cam1 images/calibration, associates right-camera images by timestamp with a 10 ms cap, conditionally runs stereo-PnP, and fixes the OpenCV `undistortPoints` call to pass camera intrinsics. Unit CI [45418359701](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/45418359701), development run [45418359699](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/45418359699), and paired EuRoC run [45418360673](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/45418360673) passed.

- The converter recovered 3,682 cam0 and 3,682 cam1 frames from the checksum-pinned 2,673,818,914-byte smoke bag. Both camera CSV timestamp streams match. The official legacy ZIP and ROS-bag URLs were unavailable in the runner, so source identity remains the existing third-party mirror plus pinned OpenVINS exports; no confirmatory identity is claimed.
- Stereo-PnP generated 3,510 visual updates across 3,682 frames. At 3,638 associated GT samples, ATE/RPE were 809.79 m / 1.20884 m per sample. The paired monocular-rotation baseline was 76,633.96 m / 80.2610 m per sample. These correspond to 98.94% lower ATE and 98.49% lower RPE, but ATE remains about 10.0 times the 80.63 m ground-truth path length.
- The paired artifact is `14934190181`, SHA-256 `1b4a40df0078f75f246e7da6f471295b11cb6bbb9c986abfd851d895304b2406`. It remains public-data smoke evidence, non-confirmatory.

**Disposition:** preserving stereo metric updates is a promising estimator improvement, not a pass. Keep accuracy **RED** until calibration, update residuals/covariance, outlier rejection, and consistency are reviewed and the improvement is repeated across the registered stereo sequences with a frozen official data identity.

**Next actions:** inspect stereo visual update status/innovation and residual distributions; verify cam0/cam1 calibration transforms and their convention against the official archive; compare open-loop and stereo-assisted drift by time segment; then run the frozen multi-sequence EuRoC split and report failures. Continue to keep the current estimator accuracy gate RED.



## Stereo-PnP health audit — PR #124 (2026-11-24)

PR #124 was squash-merged as `816605a11819a14e5e302c34d2837528f1369b89`. CI [45421082731](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/45421082731) and paired EuRoC run [45421082348](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/45421082348) passed. The run artifact is `14936091337`, SHA-256 `5deb36736f76f3ecc5f2a7a945b959701131ca73ca77337abf4b13118891692d`.

- Stereo-PnP emitted 3,510 accepted updates from 3,682 camera frames; median correspondences/inliers were 259/248.
- Six-DOF innovation NIS median was 80.41 and p95 was 629.62; 95.95% exceeded the nominal 95% chi-square reference. These rates are descriptive only: sequential updates and frontend selection violate the simple independent-sample interpretation.
- Covariance symmetry error stayed near machine precision and observed minimum eigenvalues were positive, but the covariance condition number had median 29,414.7 (p95 48,347.2).
- The estimated step-speed median was 16.47 m/s (p95 48.14 m/s), maximum position norm 2,830 m, ATE 809.79 m, and one-sample RPE 1.209 m. This is not an accuracy fix despite the large reduction relative to monocular rotation-only replay.

**Disposition:** keep estimator accuracy **RED**. Treat high NIS as a strong residual/model-review lead, not a formal consistency verdict. Verify stereo calibration and residual construction, inspect time-segment drift and rejection behavior, then repeat on the frozen multi-sequence stereo split with confirmed source identity. The vertical-slice gate passing in the same run remains pipeline smoke only: all 10 eligible target windows were positive, so discrimination remains undefined.


## Stereo attitude-Jacobian frame correction — PR #125 (2026-11-24)

PR #125 merged as `f1cc342be060f227145dc0b3641f0c7e51138603`. CI [45479238528](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/45479238528), development replay [45479238717](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/45479238717), and paired EuRoC run [45479238539](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/45479238539) passed. Artifact `14961872095` (SHA-256 `d3ec851fef4f2f3e96e5f044f1639f940a26139b48979965038e2b613f3063a5`).

- Source review found that stereo rotation residuals `log(R_measured R_predicted.T)` are expressed in the world frame, while the ESKF injects right-multiplicative attitude errors in body coordinates. PR #125 maps these through the inverse SO(3) right Jacobian and predicted rotation.
- On MH_01_easy, ATE/RPE changed from 809.79/1.20884 m to 798.95/1.19809 m (about 1.34%/0.89% lower). Median NIS rose from 80.41 to 81.55; 96.13% of updates still exceed the nominal 95% reference.
- This fixes a real linearization-frame defect, but the small metric change and persistently extreme NIS show it does not explain most of the drift. Accuracy remains **RED**.

**Next source-inspection lead:** stereo calibration objects expose camera distortion coefficients, but the current stereo frontend receives only camera matrices and uses raw feature pixels with zero/unspecified distortion in triangulation and PnP. Verify the dataset image/calibration convention, then compare distortion-aware undistortion against the current behavior before treating it as a confirmed cause.


## Calibrated stereo distortion — PR #126 (2026-11-24)

PR #126 merged as `f479e73fd8bb4affcc2c53456f12981fb6cfa561`. CI [45481879272](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/45481879272), development run [45481879357](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/45481879357), and paired EuRoC run [45481879453](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/45481879453) passed. Artifact `14963486008` (SHA-256 `2375c7e6e79a7e6349d09b56f6f89c6709c6a61e4606e6ddc7bb61562e9889ed`).

The parser's camera distortion coefficients are now passed into stereo PnP; raw feature pixels are undistorted before epipolar filtering, triangulation, and PnP. The synthetic known-distortion regression passed in CI. On MH_01_easy, accepted updates rose from 3,510 to 3,601. ATE/RPE changed from 798.95/1.19809 m to 811.82/1.19330 m. Median NIS increased from 81.55 to 89.95, while 95.58% still exceeded the descriptive six-DOF 95% reference. Thus calibrated geometry is a necessary implementation correction, but this replay does not show it is the root cause of drift. Keep estimator accuracy **RED**.

**Next diagnosis lead:** stereo measurements are currently formed as absolute poses by chaining the previous ESKF pose with a relative PnP increment, then fused using a fixed independent 6D covariance (0.08 m and 0.04 rad standard deviations). The previous pose and current estimate are temporally correlated, and PnP uncertainty varies by scene/feature geometry. Evaluate measurement-noise sensitivity and model the relative-pose/state correlation before drawing accuracy conclusions.



## Stereo-PnP covariance sensitivity — PR #127 (2026-11-24)

PR #127 merged as `ebfd8e6656abe0f9ce49e3002a09df2a7aa82406`. CI [45484468484](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/45484468484), development replay [45484468498](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/45484468498), and paired EuRoC run [45484468486](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/45484468486) passed. Artifact [14963069439](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/45484468486/artifacts/14963069439), SHA-256 `ef1ccb8f9c95fd5c7892b106cfc72c7bbd41ae19d2e27a9138bba6cdb59aaa5c`.

The paired MH_01_easy sensitivity comparison held the number of visual updates constant at 3,601 and associated 3,638 ground-truth samples:

| Stereo pose standard deviations | ATE RMSE | One-sample translational RPE | Median 6-DOF NIS | Above nominal 95% NIS reference | Median estimated step speed |
|---|---:|---:|---:|---:|---:|
| Default: 0.08 m / 0.04 rad | 811.82 m | 1.1933 m | 89.95 | 95.58% | 16.72 m/s |
| 5×: 0.4 m / 0.2 rad | 5,015.89 m | 5.1933 m | 111.71 | 98.78% | 88.20 m/s |

Increasing the fixed measurement standard deviations fivefold (25× covariance per measured axis) severely worsened trajectory drift and NIS. This is a sensitivity point, not a calibrated noise model or production recommendation. Because the PnP relative pose is chained from the previous state, temporal pose/state correlation remains unmodeled; this comparison does not identify a corrected covariance.

**Disposition:** keep estimator accuracy **RED**. Do not treat covariance inflation as a fix. Next, derive/check the relative-pose measurement covariance and its cross-correlation with the propagated state, inspect per-frame PnP geometry/uncertainty, then evaluate on additional frozen stereo sequences with verified source identity.



## Stereo PnP posterior-pose anchor — PR #128 (2026-11-24)

PR #128 merged as `5c20a9f59de82085660dee029950dbe0521c216b`. CI [45487903577](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/45487903577), development replay [45487903630](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/45487903630), and paired EuRoC [45487903596](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/45487903596) passed. Artifact [14965812720](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/45487903596/artifacts/14965812720), SHA-256 `e17ebdecd89321979bb36ed0f3533bbd0c0c92967227c602bd823a90dff5d169`.

Source inspection found that `StereoPnPVisualProvider.measure()` cached the prior world-body pose before the runner applied the current frame's visual correction. On the next frame, PnP relative motion was chained from that stale pre-update pose, although IMU propagation started from the corrected posterior. The runner now calls an optional `on_state_updated` hook after the visual update, and the stereo provider caches its pose there. A lifecycle regression test confirms the hook observes the corrected posterior.

On MH_01_easy, the paired default run has 3,601 updates and 3,638 associated samples. Compared with PR #127's default run, ATE/RPE changed from 811.82/1.1933 m to 759.32/1.0811 m (6.5%/9.4% lower). Median six-DOF NIS rose from 89.95 to 97.65; 98.81% exceeded the descriptive nominal 95% reference. Median estimated speed remains 14.99 m/s. The corrected lifecycle modestly improves trajectory metrics but does not resolve the main divergence.

The paired 5× covariance sensitivity remains severely worse: ATE/RPE are 4,859.95/5.0161 m, NIS median 120.02, and median estimated speed 84.71 m/s. Covariance inflation is not a fix.

**Disposition:** keep estimator accuracy **RED**. This corrects a frame/update-order defect on one development sequence. Relative-pose/state covariance correlation remains unmodeled, and further stereo-sequence validation with verified source identity is required before any broader accuracy claim.


## Correlation-aware ESKF and controlled degradation pilot (2026-11-29)

The experimental correlation-aware stereo ESKF (PR #131) was merged as `464a186cccc5dbff57433dad730125b1070bb74a`. The paired development replay [46275778014](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/46275778014) reported the following SE(3)-aligned results on MH_01_easy, with 3,638 associated samples per configuration:

| Configuration | ATE RMSE (m) | One-sample translational RPE RMSE (m) |
|---|---:|---:|
| Original stereo ESKF | 759.3166 | 1.081107 |
| Correlation-aware stereo ESKF | 157.8735 | 0.415098 |

The candidate reduces ATE by 79.21% and RPE by 61.60% in this single development comparison. It remains severely divergent. The candidate uses the latest IMU-propagated pose within 10 ms of camera time, whereas baseline timing differs; the comparison does not isolate the effect of stochastic cloning. PnP measurement covariance remains approximate, and the candidate's NIS and additional sequence accuracy require evaluation.

The controlled IMU degradation pilot (PR #132, [46281987669](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/46281987669)) completed successfully. Artifact [15319850845](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/46281987669/artifacts/15319850845), SHA-256 `d7add730415af60136d06a00bb4dde55b5e5aba26473b2af6cfd84febaafcaf9`.

| MH_01_easy condition | Failure events | Positive eligible windows | Negative eligible windows | Excluded windows |
|---|---:|---:|---:|---:|
| Clean | 1 | 10 | 0 | 3672 |
| IMU noise, severity 0.6, seed 42 | 1 | 10 | 0 | 3672 |
| Bias drift, severity 0.6, seed 0 | 1 | 10 | 0 | 3672 |

Counts apply separately to each frozen horizon (0.5, 1, 2, 3, 5 s); they are not independent replicates. Both perturbations were scheduled at 60–80 s relative to first IMU sample. All three failure-event files have the same SHA-256: `15c518c1a8354cb7941b5dd8dad5d34e18b2f2719974b07c447f9789988fae9a`. All three have 3,618 complete-observability samples and 64 censored-observability samples; exclusion from prediction eligibility is distinct from missing observability.

**Disposition:** estimator accuracy and real-data discrimination remain RED. The pilot verifies execution and artifact production, not predictive utility. The identical failure events are consistent with pre-existing estimator failure; the exact onset relative to injection must be verified from the event timestamps. No binary predictor is fitted from this single-class corpus.

PR #135 adds a matched ROS1/ASL IMU perturbation path for pinned OpenVINS, using a clean replay and a seeded noise episode at 80–100 s. CI passed, but real execution [46284827249](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/46284827249) was still in progress at this snapshot. The external estimator's previously reported clean ATE is approximately 0.09214 m on its own evaluation interval, not a directly matched comparison against the internal ESKF. No positive degraded OpenVINS labels are yet established. Frozen failure criteria and held-out splits remain unchanged; H1–H5 are unvalidated.


## Matched OpenVINS degradation and alignment sensitivity (2026-11-29)

The pinned OpenVINS clean/degraded pilot [46284827249](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/46284827249) succeeded (artifact 15320267106, SHA-256 `645c27a6c8671ad1618b342199f7aea320fd77c6a591faa923e7430d1bbe6b84`). Both runs use MH_01_easy, a verified ROS1 bag, and OpenVINS revision `69488123ed9362dd44b6f28e7f4680abbff1442b`. The noise episode (severity 0.6, seed 42) changed 4,000 IMU samples during 80–100 s from first IMU timestamp. Both runs exported 2,783 samples and 80 causal features. Under frozen V2, the clean replay has no event and the degraded replay has one event; at the 2 s horizon, clean has 2,701 negatives and zero positives, degraded has ten positives and zero negatives. Condition and class are confounded; no predictor is fitted.

PRs #137–138 introduced a non-training alignment diagnostic. Real run [46287795740](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/46287795740) succeeded; artifact [15321218443](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/46287795740/artifacts/15321218443), SHA-256 `cd1a302b662de53378087544bc52728dc6dfda57e98402bf273b97005c38af1e`. The diagnostic fit SE(3) using only ground-truth-associated poses up to 60 s from first IMU sample, then scored after that cutoff.

| Condition / alignment | Event onset (s) | Event offset (s) | 2 s positive windows | 2 s negative windows |
|---|---:|---:|---:|---:|
| Clean / global | none | none | 0 | 2701 |
| Clean / fixed prefix | none | none | 0 | 2420 |
| Noise / global | 46.455 | 182.955 | 10 | 0 |
| Noise / fixed prefix | 84.955 | 182.955 | 40 | 459 |

The global onset precedes injection by 33.545 s; the fixed-prefix onset follows injection by 4.955 s. Degraded fixed-prefix positive counts across 0.5, 1, 2, 3, 5 s are 10, 20, 40, 60, 100; corresponding negatives are 489, 479, 459, 439, 399. These are correlated windows, not independent events. The reported offset is the event-table endpoint and does not establish recovery.

**Interpretation:** this pilot provides evidence that full-trajectory alignment can distort temporal failure labels. The two diagnostic methods also differ in scored interval, so the comparison does not isolate alignment from censoring; repeat with a matched post-prefix interval, and audit pre-injection trajectory consistency and individual failure criteria. Ground truth remains offline-only.

PR #139 proposes a separate development V3 protocol: a 15 s fixed prefix from the first exported estimator frame, independent of injection metadata, with the fit interval excluded. This is a post-development amendment, not the same cutoff used in the diagnostic. CI [46289604415](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/46289604415) and development smoke [46289604362](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/46289604362) passed. The actual V3 OpenVINS validation [46289604416](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/46289604416) also completed successfully; artifact [15322156187](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/46289604416/artifacts/15322156187), archive SHA-256 `bb18fff2d5c2d3caff951dcabd4bca83df894c4369f425f0582be6db330343e5`. Its manifest records `SHIELD_VIO_FAILURE_V3`, the 15 s prefix, separate canonical outputs, and `test_partition_loaded: false`. The paired development audit reports zero events and zero positive windows for clean MH_01_easy; the IMU-noise run has one event beginning at 84.955 s, after injection at 80 s. Positive/negative eligible-window counts are 10/489, 20/479, 40/459, 60/439, and 100/399 for 0.5/1/2/3/5 s; clean has 0 positives and 2,450/2,440/2,420/2,400/2,360 negatives. These are correlated windows from one clean/degraded development pair, not independent trials or evidence of predictive utility. V2 remains reproducible; no confirmatory protocol change, test access, predictor fitting, or H1–H5 validation is claimed. Any amended protocol must be frozen before held-out testing.


## Internal ESKF diagnostic evidence (2026-11-29)

PR #139's paired MH_01_easy run [46289604422](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/46289604422) produced artifact [15322083791](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/46289604422/artifacts/15322083791), archive SHA-256 `34dc4e7f729dc2c2ca642831f791b58c3416e86bf0f9ae95cf2caaa6276d2836`. The post-hoc IMU convention audit scored `R_WB f_B + g_W` best (0.715 m/s² RMSE against a smoothed ground-truth position second derivative); direct gyro/body-rate RMSE was 0.0524 rad/s versus 0.2881 rad/s for reversed orientation-rate convention. The mean gyro residual was approximately [-0.0032, 0.0213, 0.0784] rad/s. These diagnostics make gross unit, quaternion-direction, and gravity-sign errors less likely; they do not establish an estimator bias calibration or explain the trajectory failure.

The stereo-PnP ESKF still has **RED** accuracy: ATE/RPE 759.32/1.0811 m, 3,601 accepted visual updates, median six-DOF NIS 97.65 (98.8% above the descriptive 95% chi-square reference), median step speed 14.99 m/s, and maximum position norm 2,638.55 m. The 5× measurement-covariance run worsened ATE/RPE to 4,859.95/5.0161 m. The correlation-aware relative-pose candidate reached 157.87/0.4151 m, but remains severely divergent; its latest-IMU-pose timing differs by up to 10 ms, so the comparison does not isolate covariance cloning. Covariance remained symmetric and positive in the reported audit, which does not establish model consistency.

The default internal state starts at identity attitude with covariance `P0 = 1e-3 I` (attitude standard deviation about 1.81°); the post-hoc audit found a 65.42° initial ground-truth tilt from identity. The same isotropic initial variance gives a gyro-bias standard deviation of about 0.0316 rad/s, below the approximately 0.0784 rad/s mean residual in the convention audit. This makes initialization and prior covariance a concrete high-priority hypothesis, not a confirmed root cause. The IMU-only gravity-alignment sweep rejected all tested initial windows through 2 s as nonstationary. Large later attitude errors remain subject to the global-position-alignment diagnostic limitation. Oracle attitude and GT-derived gyro-bias runs are counterfactuals, not estimator fixes. Next: verify PnP/extrinsic transform composition with deterministic known-motion geometry; quantify relative-pose/state correlation and scene-dependent covariance; inspect residuals before introducing innovation gating; and verify the error-state reset Jacobian. Do not tune against held-out data.


## CI handoff update (2026-12-03)

A fresh PR #139 OpenVINS workflow run failed during the pinned estimator build, before OpenVINS execution: container Git rejected the restored host-cached checkout at `/workspace/.cache/openvins_noetic_ws/src/open_vins` with “dubious ownership.” This is a runner/cache ownership issue, not a V3-label or estimator-result failure. PR #139 adds a narrowly scoped `safe.directory` entry for that exact checkout (commit [df59f89](https://github.com/panagiotagrosdouli/SHIELD-VIO/commit/df59f89eceb24e3535c766298e2230698199b491)). On that head the unit-test job passed; OpenVINS, paired MH_01, and development-sequence reruns were still in progress at handoff. Do not treat the fresh real-data rerun as verified until those workflows finish.


## Development reruns and class-balance decision (2026-12-10)

- PR #139 candidate `ad9ae8de5143be5b7918703c6ea0beb194964350` passed the real OpenVINS replay [48432409785](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/48432409785), including the pinned dependency build on the restored cache. Artifact [16349173950](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/48432409785/artifacts/16349173950), archive SHA-256 `d3b59ddb778e826716b492172274b3a450f9eeb36ef8366e996343600107d62c`. The V3 clean MH_01_easy run again has zero failure events and 2,420 negative eligible windows at 2 s; the degraded run has one event, 40 positive and 459 negative windows. Aggregate at 2 s: 40 positives, 2,879 negatives, 2,647 excluded. One independent degraded event cannot support model training, calibration or generalization claims.
- The paired internal benchmark [48432409703](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/48432409703) passed execution, artifact [16347699266](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/48432409703/artifacts/16347699266), SHA-256 `286d37107bb4c9e936d7faa074c17fc537611b9d0a6d68fe2507f0bd2b0927dc`. Stereo baseline ATE 759.3166 m, correlation-aware ATE 157.8735 m: accuracy remains RED.
- PR #141 candidate `fabbe5e44598979252ab0b6f196a6baa25716d17` passed CI [48433602661](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/48433602661) and the [six-sequence V3 development matrix](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/48433602800). The complete matrix contains twelve internal rotation-only ESKF runs (six clean, six matched 60–80 s IMU-noise episodes; severity 0.6, seed 42). Aggregate audit artifact [16349965066](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/48433602800/artifacts/16349965066), SHA-256 `ba784b3de4e4e037c307b15a95ca1e50d95fc8e5b6412ea7902cb9341fa567ec`. At each of the five horizons, train has 40 positive / 0 negative / 11,864 excluded, calibration 40 / 0 / 8,780, validation 40 / 0 / 9,216. All twelve runs have positive windows, none has negative windows. The 120 positives are correlated windows, not 120 independent failures. Discrimination is undefined and no training is authorized.

**Decision:** prioritize a separate OpenVINS stereo development corpus. Do not mix estimator-specific feature schemas or alter the V2/V3 definitions to manufacture negatives. PR #142 adds opt-in cam1 acquisition with separate observed provenance, a sensor-only ROS1 writer, and a matched MH_02_easy replay starting at bag time zero. Reconstructed bag record times equal header times, so these are not bitwise equivalents of original recorded ROS1 bags; compare only within the new pair. New [pilot 48498209927](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/48498209927) is in progress at this snapshot; no results claimed. V3 remains a development amendment, held-out data remain unopened, H1–H5 unvalidated. PR #139 is reported non-mergeable by GitHub at this check; do not merge until the branch state is resolved and revalidated.


### Integration and stereo acquisition regression follow-up (2026-12-10)

PR #139 was merged as `a880db1f290b8b67cffc8ea47606a56b2401e5c8` following the successful V3 development reruns, and PR #141 was merged as `695c25a6deb0cf13029a2df5835a21669e423111` following the successful twelve-run audit and CI. The V3 configuration is now on main as a **development-only** amendment; the confirmatory configuration still references V2. PR #142 was retargeted to main and remains draft.

The initial stereo pilot [48498209927](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/48498209927) and ordinary acquisition workflow [48498209741](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/48498209741) failed in acquisition before estimator execution. Google Drive retrieval failed and the aggregate fallback extracted members, but the new subset partition attempted to compare absolute paths to a relative root. PR #142 commit `c3746f9ed246dcb4284b2cd8137bdf7a6ef7a8b9` normalizes both paths; `44e1bba8e052fa517f4bea72116d7b7baf8d6b10` adds a mixed-path regression test. The candidate `138236c8460bef06765d966b08c52f8c67603e89` also expands pilot trigger paths and passed [CI 48498644292](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/48498644292). Corrected [stereo replay 48498644402](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/48498644402) and [ordinary acquisition 48498644344](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/48498644344) are in progress. No MH_02 OpenVINS accuracy or V3 labels are yet claimed. Do not fit a predictor or open held-out data before the development corpus, its provenance and class balance are validated.


### Corpus readiness validation and next OpenVINS matrix (2026-12-10)

PR #143 merged as `e83e21c87fbf89a7d9f7f1e149c9b0898a186f40` after CI [48499443634](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/48499443634) and real-data readiness smoke [48499443929](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/48499443929) passed. The audit artifact [16380305928](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/48499443929/artifacts/16380305928) has archive SHA-256 `2a86667269689c3a9479ac45bbab2a2a4f879cdda6a150ddd74c3ef5b37b514e`. At 2 s the existing MH_01 pair has 40 positive and 2,879 negative eligible windows, one failure event, and no invalid canonical runs. The other six registered development sequences are missing, with no calibration or validation events. The readiness check correctly reports minimum checks failed, training not authorized, test partition not loaded.

PR #142 corrected ordinary acquisition run [48498644344](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/48498644344) passed. In [48498644402](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/48498644402) stereo acquisition and reconstructed clean/degraded sensor bags passed; estimator build/replay remained incomplete at this check. Do not equate acquisition success with estimator accuracy.

PR #144 stages a manually dispatched six-sequence OpenVINS matrix, using registered split membership, a successful MH_02 replay/artifact prerequisite, and 12 planned runs with two parallel jobs. The matrix is not dispatched. Its aggregate audit excludes the original MH_01 bag smoke because replay start and record-clock provenance differ. No confirmatory protocol change, predictor fitting, held-out access, or H1–H5 claim.


### Successful MH_02 stereo replay and pre-injection audit (2026-12-10)

PR #142 candidate `138236c8460bef06765d966b08c52f8c67603e89` completed the [MH_02 stereo replay 48498644402](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/48498644402) successfully, including the pinned OpenVINS build, both estimator replays without ground truth input, canonical V3 import, label audit and artifact upload. Artifact [16380703427](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/48498644402/artifacts/16380703427), archive SHA-256 `33d173b6284630e9298f09eb92e3de860c63df39be0632221827a205e10c6b8e`. Both runs exported 2,258 state rows. The reconstructed sensor-only bags use sensor-header record times and replay start zero; do not pool with the original MH_01 bag smoke.

| Horizon (s) | Clean positive / negative | Noise positive / negative |
|---|---:|---:|
| 0.5 | 0 / 1924 | 10 / 251 |
| 1 | 0 / 1914 | 20 / 241 |
| 2 | 0 / 1894 | 40 / 221 |
| 3 | 0 / 1874 | 60 / 201 |
| 5 | 0 / 1834 | 100 / 161 |

The clean replay has zero events; the noise replay has one event (60–80 s episode, severity 0.6, seed 42). At 2 s the pair totals 40 positive and 2,115 negative eligible windows (1.856% positive). One event is not 40 independent observations. ATE/RPE were not established by this workflow; NIS and visual tracking observables remain unavailable in the imported state export. The pilot demonstrates execution and label availability, not generalization, training readiness, or confirmatory source identity.

PR #145 candidate `7367d0367f4d43a699c0b0ceaabf697ce1562c3d` passed [CI 48500354564](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/48500354564) and [real MH_01 pre-injection audit 48500354718](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/48500354718). Artifact [16380153001](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/48500354718/artifacts/16380153001), archive SHA-256 `69c84bf8c140c38229eb13fa187b295f28cbc7e2606e4394c480fde2ec528791`. The logged report shows 701 exactly matched pre-intervention timestamps, zero unmatched samples on either side, zero rows differing at rtol 1e-8/atol 1e-10, 661 timestamps with a 2 s horizon ending strictly before intervention, zero eligibility disagreements and zero label disagreements among 360 jointly eligible targets. The degraded event starts 4.955 s after injection; no clean event. These are descriptive findings for the existing MH_01 pair, not proof of causal equality, no leakage, or failure attribution.

During review of PR #144, the aggregate matrix step was found to search for `canonical_manifest.json` although the canonical writer and reader use `manifest.json`. Candidate [a7c6043](https://github.com/panagiotagrosdouli/SHIELD-VIO/commit/a7c6043e7d462d18d42d04d3865721084e24bd5a) fixes discovery to select only `*/canonical_v3/manifest.json` and adds a regression test executing the workflow's shell discovery against clean/noise and noncanonical fixture paths. Fresh candidate CI is required; the full matrix has not been dispatched. PRs #142, #144, #145 remain draft at this check. No estimator accuracy promotion, predictor fitting, test partition access, or H1–H5 validation is authorized.


### Development matrix integration (2026-12-10)

PR #142 merged as `81cd3c97ad485317e13511e5b612a1c0fa337e6e` and PR #145 as `fd2bc5f035653cdacc1b18d7418fecf22bdce895`; their main CI runs [48501740370](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/48501740370) and [48501791742](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/48501791742) passed. PR #144 was retargeted to main and synchronized at `a4691d31844c5e8bf066835380202d22e57c68c2` with only the three intended matrix files changed. Both candidate CI runs [48501918690](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/48501918690) and [48501909595](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/48501909595) passed. PR #144 was squash-merged as `cced88d05d01132a8c4e507dc86529984265320a`.

The [six-sequence development matrix](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/workflows/openvins-development-matrix.yml) is now on main. Manual dispatch is required with `validated_pilot_run_id=48498644402`; the original successful MH_02 pilot and retained artifact satisfy the declared prerequisite. The complete matrix has not yet been dispatched at this check. New stereo replay on the synchronized candidate was still in progress. Do not treat CI or integration as benchmark validation. No training, held-out access, confirmatory change or H1–H5 claim.


### MH_02 stereo pre-intervention consistency (2026-12-10)

PR #146 candidate `21b4c5c4efacad5eb732839728b85d0090a15f9a` passed [CI 48502399026](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/48502399026) and the [paired audit 48502399053](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/48502399053), and was squash-merged as `b3dde97ba4f3b244719ce7691bfad85ba9540c68`. The real MH_02 reconstructed stereo pair audit artifact [16382480276](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/48502399053/artifacts/16382480276) has archive SHA-256 `6e20b220c048f9259e4f4384bfe37e5fbe0b986cd92110a3ae35185b46a0105f`. It reuses the successful pilot 48498644402, not an independent trial.

| Horizon (s) | Matched timestamps with horizon ending before injection | Jointly eligible targets | Label disagreements |
|---|---:|---:|---:|
| 0.5 | 408 | 107 | 0 |
| 1 | 398 | 97 | 0 |
| 2 | 378 | 77 | 0 |
| 3 | 358 | 57 | 0 |
| 5 | 318 | 17 | 0 |

Across horizons the same 418 pre-intervention timestamps matched exactly, zero unmatched timestamps, zero feature rows differing at rtol 1e-8/atol 1e-10, and zero eligibility disagreements. No clean event; one degraded onset 7.22 s after intervention (67.22 s relative to first IMU sample). This is a descriptive consistency check, not proof of no leakage, causal attribution, prediction lead time, or generalization. The five horizons reuse the same data. MH_01 original recorder-clock and MH_02 reconstructed sensor-clock experiments remain separate. The full six-sequence matrix is still not dispatched at this check; no training or held-out access.


### Stereo matrix integrity preflight (2026-12-10)

PR #147 candidate `badb8c6d3fd0589e6b9110fed3ce960f97ed6759` passed [CI 48503206727](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/48503206727) and [real partial-corpus preflight 48503206843](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/48503206843), and was squash-merged as `65163539b19b768adde22ddb024a7e697201a2dd`. Artifact [16381932203](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/48503206843/artifacts/16381932203), SHA-256 `a50ebb2502b99c0310f9ceb2cb5555cac4ded0583a98dee88b1d5aff82ed6c1d`, reuses the known MH_02 stereo pair. Observed: 1/6 valid pairs, zero invalid pairs, zero unexpected entries; MH_03_medium, V1_01_easy, V1_02_medium, V2_01_easy, V2_02_medium missing. Calibration and validation lack both classes for all five horizons. The report correctly sets minimum_data_checks_pass=false, training_authorized=false, confirmatory=false, test_partition_loaded=false. This confirms rejection of incomplete data, not full-corpus validity or predictor performance. Full matrix still requires manual dispatch. No held-out access or training.


### Full matrix started; independent post-run audit integrated (2026-12-10)

The [development matrix run 48503753343](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/48503753343) was manually dispatched on main at `f73ec50af4a42a243d30618b744094ee5591587d`, before PR #147 merged. Its pilot gate passed. At this check MH_02_easy and V1_01_easy completed acquisition and reconstructed-bag preparation and were building pinned OpenVINS. No full-matrix result is claimed.

PR #148 candidate `ea86d95ea72915ff449fd2b1998a2124651390e9` passed [CI 48504486095](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/48504486095) and [48504473705](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/48504473705), and was squash-merged as `33192865d3d0f4c7830475b40439c9e908da30df`. The new read-only [post-run integrity workflow](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/workflows/stereo-matrix-postrun.yml) can audit artifacts from the completed main-branch matrix using current trusted code. It has a completion trigger and a manual fallback with run ID 48503753343. Its actual artifact audit is not yet verified. No changes to the in-flight experiment, no training or held-out access, and no scientific accuracy claim.


### MH_02 repeated replay checksum comparison (2026-12-10)

Compared recorded manifest hashes from successful stereo pilot runs [48498644402](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/48498644402), [48499978895](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/48499978895), [48501475862](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/48501475862), and [48501918642](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/48501918642). All four report the same source subset SHA-256 `bea2661637a1aef840ebf7fd899b3ddc9881b728d48356a138f05578202e4ed8`, clean bag SHA-256 `e6a99327869ecec6b6492d570536cd7f6c3b10fff10fd8dfbb86d7fcccb2ebec`, failure definition and feature schema hashes, and 2258 external state rows per condition. Clean/degraded failure event and prediction target CSV hashes match across all four runs. Clean has zero events; degraded has one event. The three later runs match each other for both prediction dataset CSV hashes, but differ from the original pilot: clean original `1780a16244c061049c05e31959e2f3215c4dd6827a6e4e9bc6533da852a11d2a` vs later `72b33c5b5e7aa1a1f92b09c695dc85d6c0d7f3e8869b87f09415abb3820f613f`; degraded original `b277ca15c39e6dafcd833ff0de092466575799dc5c017efe7d88851ebe9ac3ba` vs later `e0756a3c85e255cc007081d2669e8e95f06239562905aef247132124ce1715f7`.

This is a comparison of logged hashes, not a byte-level artifact re-verification or a feature-level numerical comparison. Cause of original feature CSV differences is unresolved; do not claim complete reproducibility across revisions or count repeated replays as independent events. Main CI 48504942640 passed. Matrix 48503753343 remains in progress with no uploaded artifacts at this check. No fitting or held-out access.


### First three matrix pairs and V1_02 recovery in progress (2026-12-10)

[Matrix 48503753343](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/48503753343) has three successful sequence pairs: MH_02_easy (artifact 16384910085), V1_01_easy (16383906316), MH_03_medium (16385112046). At 2 s, logged eligible positive/negative counts are 40/2115, 80/3450 and 40/2656 respectively. Train subtotal 120/5565; calibration partial subtotal 40/2656. MH_03 has 2310 external state rows per condition and zero clean/one degraded event. V2_01 and V2_02 remain in progress. Do not pool partitions for fitting or treat correlated windows as independent events.

V1_02 original matrix replay failed strict stereo timestamp equality after the registered fallback acquisition. Diagnostic [48506763738](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/48506763738), artifact 16385265907 (SHA-256 `787ada28adb3f9246b6746331ae9e22bcc92afa264603d19476b97511508ba87`), found 1710 cam0 and 1711 cam1 timestamps, 1710 exact pairs, no duplicates or internal unmatched frames; only terminal cam1 timestamp 1403715609412143104 lacks a pair. PR #149 merged as `85e4de9e22f28e6c77a17aee0ae808743c6a5651`. PR #150 proposes a development-only narrowly scoped terminal omission with explicit receipt; both candidate CI runs 48508011119 and 48508000166 passed. [Recovery run 48508011321](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/48508011321) passed registered acquisition and bag reconstruction, and is building OpenVINS. Full replay results are pending; #150 remains draft. The registered fallback subset hash covers cam0 and IMU; the separately observed cam1 hash `103bbbf304d36e651249e21aad0ab9ec13fb0ea5fc3c3259f65dbdc9f112ce28` should also be checked before combining recovered artifacts. Original failed run is retained; recovery is a distinct revision and must be audited with explicit provenance. No training or held-out access.


### Successful V1_02 recovery and integration (2026-12-10)

[Recovery run 48508011321](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/48508011321) completed successfully at candidate `3ddd908c03800646d61190db5aab654b666de307`. Artifact 16386015282 SHA-256 `dd4620d33bf5aa5cee1dd90bea45ea21cb35db22f338f3a76250c56c6023ae59`. Logged cam1 subset SHA-256 matches the diagnostic `103bbbf304d36e651249e21aad0ab9ec13fb0ea5fc3c3259f65dbdc9f112ce28`. Reconstructed 1710 stereo pairs with the registered terminal omission; 1610 estimator state rows per condition; zero clean and one degraded failure event. Positive/negative eligible windows at 0.5/1/2/3/5 s: 10/2391, 20/2371, 40/2331, 60/2291, 100/2211. PR #150 squash-merged as `cd780349a9230a514fcd1e7949f7a688875ffe35` after CI and real recovery success. PR #151 CI 48509464769 and 48509454992 passed; squash-merged as `2de9cf5f1b3d3dcfe2951e9ab3b3e3b153d8db74`. Its recovered-corpus workflow is manual and not yet executed.

Five sequence pairs (10/12 runs) now succeeded across the original matrix and separate recovery. V2_02 remains in progress in the original matrix. At 2 s train totals 120/5565, calibration 80/4987, partial validation 80/2905 positive/negative windows; no fitting or pooling across partitions. Original V1_02 failure remains recorded. The recovery assembly must verify actual artifacts and strict preflight before scientific review; neither training nor held-out access is authorized.


### All development replay pairs executed; recovered corpus audit pending (2026-12-10)

Original [matrix 48503753343](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/48503753343) completed with five successful sequence pairs and the recorded V1_02 acquisition/reconstruction failure; the distinct recovery 48508011321 succeeded. V2_02_medium artifact 16387630100 SHA-256 `770777de316cb2217140f6dda3c282adcf9b58d06567ca6af639e72016a6857a` reports 2265 external state rows per condition, zero clean and one degraded failure event, 40/3012 positive/negative eligible windows at 2 s. Logged 2 s counts across six pairs (including recovery): train 120/5565, calibration 80/4987, validation 120/5917; descriptive total 320/16469, 16789 eligible windows. These are not independent samples and are not pooled for fitting.

Independent [original post-run audit 48510531717](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/48510531717) succeeded as a diagnostic job, but reported five valid pairs, invalid V1_02 missing clean bag receipt, minimum_data_checks_pass=false, ready_for_scientific_review=false, training_authorized=false. Artifact 16386205535 SHA-256 `3ca96d75e631b64c6d47f77b9841e977a6262adc4e5b0902c649756bd55e9443`. PR #152 adds a read-only path-scoped PR validation trigger for the exact recovered matrix audit to run on actual retained artifacts; candidate `b16ed5fee2098f29271d79d0385625009809e2cf`. No new replay or training. Recovered audit and scientific review remain outstanding.


### Recovered matrix preflight PASS; scientific readiness review (2026-12-10)

[Real recovered matrix audit 48510951153](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/48510951153) passed, artifact 16385522961 SHA-256 `fd071ccbfb197fd70fd9cd65f49974af8ab46e27b4c1977ccf1a68477e5d27d6`. The assembly verified the V1_02 acquisition receipt and registered cam1 checksum, the exact terminal omission, and the five original successful sequence pairs. The preflight reports 6/6 valid pairs, zero missing/invalid/unexpected entries, zero minimum-data blockers, minimum_data_checks_pass=true, training_authorized=false, confirmatory=false, test_partition_loaded=false. PR #152 candidate `b16ed5fee2098f29271d79d0385625009809e2cf` passed CI 48510951075 and 48510940936 and was squash-merged as `718b2b34b11ca7cfd632d0e83b505a39deaf6fd5`.

Scientific review of per-condition logged 2 s counts (descriptive, not an actual trained/evaluated predictor):

| Partition | Independent sequence identities | Clean eligible negatives | Noise eligible positives | Noise eligible negatives | Clean/noise events | Prevalence | Condition-oracle AP |
|---|---:|---:|---:|---:|---:|---:|---:|
| Train | 2 | 4335 | 120 | 1230 | 0/3 | 2.11% | 8.89% |
| Calibration | 2 | 3196 | 80 | 1791 | 0/2 | 1.58% | 4.28% |
| Validation | 2 | 3735 | 120 | 2182 | 0/3 | 1.99% | 5.21% |

All 320 eligible positives at 2 s occur in the six noise runs, and all eight labeled events occur in those runs (clean zero). All noise runs use the same severity, seed and injection timing. The hypothetical two-valued score 1 for noise, 0 for clean has average precision P/(P+N_noise) because all positives lie in the high-score group; this is a privileged-condition oracle, not a deployable baseline or a trained result. Window-level prevalence and AP can be misleading given temporal dependence and condition identity confounding. Six source sequences, eight events, only three training events and two calibration events cannot support a reliable generalization or calibrated-probability claim. Before fitting, review development-only diversity (vary injection schedules/seeds/types, retain clean negatives and natural failures when available) and freeze expanded provenance, with grouped evaluation and no condition metadata or injection clock in features. Do not change the confirmatory V2 protocol, open held-out data or claim H1–H5 support. Training remains unauthorized.


### Proposed stereo development diversity design (2026-12-10)

Added `configs/paper/stereo_diversity_plan.yaml` and `scripts/plan_stereo_diversity.py` with validation tests. Proposed seven new IMU conditions crossed with the existing six stereo development sequences (42 additional replays, 14 per partition). Existing 12 recovered-corpus runs remain unchanged. Includes noise at 0.2/0.4/0.6 severity, two independent noise seeds at the identical high/early setting, and deterministic bias drift, scale factor and axis failure. Start/duration vary with a conservative prefix and five-second margin inside the previously required 80 s sensor coverage. Actual per-sequence coverage must be verified before execution. These engineering choices are exploratory after pilot review; this is not a full factorial or causal isolation of severity/timing effects. Deterministic perturbations are not seed replications. No visual degradation implementation, no acquisition/hash freeze, no replay, no fitting and no held-out access in this commit. Next: parameterize reusable replay, enforce source identities and per-run provenance, run bounded pilots before launching the expansion.

### Diversity timing audit and proposed common-schedule revision (2026-12-10)

[Timing audit 48517058755](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/48517058755) and [CI 48517058411](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/48517058411) completed at `2ab27a767135d611e43c4ffea254e38e146add6e`. The logged timing result is 32/42 feasible, 10 blocked; artifact [16390856063](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/48517058755/artifacts/16390856063), archive SHA-256 `62e07454ac175abb4c3052800d1deeed92b44db278da6ff7d1cbcfc71b0dbea3`. All seven MH_02_easy conditions and three MH_03_medium conditions (noise_low_early, noise_high_early, noise_high_early_repeat) failed across all five horizons. First clean state times were 39.12 s and 19.54 s respectively. The audit is a diagnostic success, not authorization to replay. Original plan remains available at `2ab27a767135d611e43c4ffea254e38e146add6e`.

Candidate revision uses common starts of 60 s and 65 s and durations of 10 or 15 s, retaining the seven condition IDs, kinds, severities, seeds, six registered sequences, and five-second margin within 80 s. Shortening late episodes is an engineering trade-off to preserve that margin; these schedules are not tuned on degraded outcomes and do not constitute a factorial experiment. Timing was revised using clean development reference support (including calibration/validation); this remains exploratory, not an independent confirmatory design. The PR audit must verify all 42 schedules against real clean artifacts; no new replay, predictor fitting, test partition access or claim promotion. Even 42/42 timing feasibility does not authorize replay or guarantee perturbed observability.

### Common timing revision accepted; bounded pilot candidate (2026-12-10)

PR #153 candidate `d957aa887532b83114fead0e950757a30879a8df` passed [CI 48639761292](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/48639761292) and [real timing audit 48639761539](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/48639761539). Artifact 16453601388 SHA-256 `d7497d8d669439e58a942821c96aed8e68769307ef41aba668edf4764a023efd`; 42/42 timing checks passed, zero blocked. Squash-merged as `b0dd44d805dc818f055957c57b9743b6ec46b23c`. Feasibility uses clean references only, not perturbed outcomes.

Next candidate adds registered episode resolution, provenance receipt linkage, distinct diversity artifact names, and a bounded train-only MH_02 bias-drift paired replay with five-horizon pre-intervention consistency checks. The pilot validates the exact prior timing artifact and plan blob; the original legacy defaults remain unchanged. The source must have a predeclared verified acquisition checksum; this does not establish full stereo source identity or confirmatory equivalence. No new replay result is claimed, no full matrix, fitting, held-out access or H1–H5 promotion.

### Gated diversity matrix candidate (2026-12-10)

Source verification #157 merged at 967803eb5b365cc94629706a8ca54146afe1ec03: six fresh stereo source checks verified (MH_02 run 48644992321, remaining five run 48650264579, summary artifact 16457327232). #154 merged at 48130bd2e59badd11b74ef6c350777215284cdeb by explicit integration request while the real pilot remained unvalidated. First attempt 48641252275 failed during build with unavailable logs/artifacts; second attempt remains in progress. No successful pilot is claimed.

Candidate workflow is manual dispatch on main only, requires a completed successful bounded pilot at the exact reviewed revision and the exact nonexpired pilot artifact ID and digest, rechecks artifact bytes, receipts, canonical identity and all five pre-intervention diagnostics, then resolves the 42 registered conditions. Two concurrent paired replay jobs maximum; the pilot condition is replayed once within the matrix and its earlier pilot is not counted twice. This costs up to 84 clean/degraded estimator executions, and repeated clean controls are not independent replicates or added to the degraded target aggregate. New matrix acquisitions require frozen cam1 verification. The final review checks all distinct conditions and reports descriptive targets, including possible zero-event runs. No launch, training or held-out access; CI and successful pilot evidence are required before dispatch. The bounded pilot revision allowlist must be explicitly reviewed and updated if the pilot implementation changes.

### Development event diversity review candidate

The manual gated matrix implementation #158 merged as 44070d19f344caecc700fff149eca9f092a4548a; no replay matrix dispatch. The first bounded bias-drift pilot failed at build with logs unavailable, and its retry remains in progress. This candidate quantifies event concentration by source sequence, distinct condition/seed groups, zero-event runs, eligibility/censoring and the fixed privileged clean/degraded condition oracle AP on retained real preflight evidence for all five horizons. The oracle is not a deployable baseline or model performance, and the same sequence under several interventions remains dependent. For the future expanded matrix the descriptive report uses degraded targets only (no duplicate paired clean controls; the binary clean/degraded oracle is undefined without clean controls). No threshold for statistical adequacy, training authorization or test access is introduced. Real diagnostic workflow and CI pending.

### Verified bounded pilot and explicit gated launch request (2026-12-10)

Second attempt of [48641252275](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/48641252275) succeeded, job 149536653362. Artifact 16461410138, SHA-256 `8ca2972a1b689f3f4e3978deb659f88298864c1230854fd4bd777aa312ed1c08`. 418 matched pre-injection samples, zero unmatched/feature/eligibility/label disagreements, jointly eligible counts 107/97/77/57/17 at 0.5/1/2/3/5 s. Clean zero events, bias drift one event 4.32 s after injection; at 2 s clean 0/1894, degraded 40/163 positive/negative windows. Earlier failed attempt remains recorded. #160 CI 48655973773 and real audit 48655973818 passed; artifact 16460206391 SHA-256 `be514ae4f21a970b9df88eca393923070f4a88beac5b9ab6fef6963ea119360a`; merged 8defa40ed1441a63f24b9d6ea004ae39d993b5ec. Explicit launch receipt pins the successful pilot artifact; a main push introducing that dated file triggers the existing independent gate because connector lacks workflow dispatch. No automatic replay on PRs or unrelated main changes. The gate must independently validate the successful run, artifact bytes, receipts and five diagnostics before any matrix jobs; no matrix result yet. Two parallel jobs, 42 pairs (84 estimator executions); no fitting, held-out access or H1–H5 promotion.

### Expanded development matrix running; combined corpus review candidate

[Matrix 48656955094](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/48656955094) started on main at 019f072aa4ad13d9c101cb122e422056cbb37beb. Gate job 149547245076 succeeded, recomputed pilot receipt and five-horizon diagnostics; gate artifact 16461830339 SHA-256 `084590b168dd9d9cd26f53608ed325725832b114cd5f24995922f1a11cb180c2`. First two MH_02 noise jobs in progress; no completed expanded pair at check. #161 CI 48656915417 passed. Candidate read-only combined corpus review compares real pilot clean target summaries to baseline and, after successful matrix completion, combines 12 original runs plus 42 new degraded runs = 54 distinct run identities from six source sequences. Repeated 42 clean controls and standalone pilot not counted; compare clean target counts/events against baseline and report differences, not feature equality. No replays or fitting in this candidate; no final corpus result yet.

### First two expanded pairs passed; predictor corpus preparation candidate

At matrix 48656955094, MH_02_easy low noise and medium noise paired replays succeeded. Low-noise artifact 16462313630 SHA-256 `735b98e37629088413cccbcb862b6e2e6f11a74358d8ad3e39bf3f4c8ea9017a`: no degraded failure events, 2 s positive/negative/excluded 0/1894/364. Medium-noise artifact 16462108612 SHA-256 `90b4d9c852a06b2912374d2d54c3b93e6ed3899fd3935acfe76a019bc6bfb8fb`: one degraded event, 40/422/1796. Both clean controls zero events. Counts are descriptive and not independent across conditions; remaining 40 pairs uncompleted at check. #162 CI 48657410427 and actual pilot comparison 48657410585 passed; merge 4fcd49982f14aa3daf5a7987a4b8f460dc1e1eec, clean target summaries agree with baseline. Candidate materializes only verified canonical files into existing split-safe predictor loader layout, using four real train runs in PR checks, 54 distinct run identities after successful matrix completion, 18 per partition; validates all horizons, hashes, ordered feature schema and clean summary consistency. No fit or test access. Full corpus and PR checks pending.

### Baseline signal availability audit candidate

#163 merged as af00204de649d1527490ad9d971f52d5fd1d0248, CI 48661501261 and real four-run materialization 48661501294 passed. Artifact 16463810666 SHA-256 `83a6ddb2dedcc3662d8222f81ec85cc47777006f810d85d11bddb4ce02e8d250`, zero clean target summary mismatches, partial_fixture=true. Candidate checks H-COV-TRACE, H-FEATURE, H-NIS and H-SURVIVAL using exact canonical signal/missingness pairs, all five horizons, real partial train fixture. Scores for unavailable measurements are NaN with explicit validity, not zero; record coverage and constant signals. No baseline ranking, fit, tuning or eligibility change. Before full comparisons define common eligible support and report abstention separately; four runs from one source do not establish availability across partitions. Full matrix still running; no authorization for training or held-out access.

### Real-data fixed covariance diagnostic candidate

#164 merged as be7179f9189aca4df691a0e068961292cccba847; CI 48662047890 and real signal audit 48662048033 passed (artifact 16464520496). Four real MH_02 train runs: 4511/4511 eligible covariance observations at 2 s; NIS, tracked feature count and survival ratio 0/4511 each. These unavailable signals are not fabricated. Matrix 48656955094 has four successful noise pairs. New high noise seed 303: one event, 2 s 40/190/2028 positive/negative/excluded; seed 404: one event, 40/229/1989. Low and medium noise results recorded above. Candidate fixed raw covariance discrimination uses exactly eight distinct real train identities across MH_02 and V1_01, pinned artifact bytes and receipt/target checks, no duplicate clean controls. Report per-run and sequence-grouped/pooled AUROC and average precision, missing support for all registered deployable signals, all five horizons. One-class metrics undefined, no fit, calibration, threshold selection, held-out access or performance claim. Expected 2 s eligible counts 240/8300 before any covariance missingness. Actual diagnostic and CI pending.

### Real fixed covariance discrimination and causal growth candidate

#165 CI 48662857270 and actual train diagnostic 48662857382 passed; merge 0975dd39059c7ec06f80ac6ebf14a60c8b83f824, artifact 16464091099 SHA-256 `89cb4718c633a1327f33e176711995d28b411bf6e8005616e93bec22b754a275`. Eight real train runs, 2 s 240/8300 positive/negative, pooled AUROC 0.6904302209 and AP 0.0510833629, prevalence 0.0281030445. MH_02 AUROC/AP 0.7103801546/0.0565969682; V1_01 0.8163804348/0.4886643129. No fitting, threshold, calibration or generalization claims. Candidate causal log covariance growth uses an observed positive covariance at or before t-1s, with max extra lag 0.1s, divides log ratio by actual elapsed time. Missing/zero/stale history unavailable. Compare raw and growth on exact common eligible support, per-run and sequence, all five horizons, real prefix-invariance checks and synthetic unit tests only for software correctness. Lag chosen as fixed engineering diagnostic, not optimized; no method selection or fitting. Real diagnostic and CI pending. Matrix still running (4/42 passed at check).

### Expanded bias-drift and scale-factor pairs completed; repeatability candidate

At matrix 48656955094, six pairs succeeded and two active. Matrix bias drift artifact 16465280058 SHA-256 `41ca51a3d968c2e2cb5b424a1979c09fdd0a0316b8cd2e5f3348c89e8737714b`, one event, 2 s 40/163/2055 positive/negative/excluded, identical target counts to initial pilot at all five horizons. Scale factor artifact 16463903173 SHA-256 `5c3fa33498bedf01e54788a20abf18f8711190e2ba61e38270617745be7c670c`, one event, 2 s 40/208/2010. Clean controls zero events. #166 CI and real diagnostic 48664304398 passed, 2 s common support 8540, raw AUROC/AP 0.690430/0.051083 vs growth 0.559870/0.030224. Candidate read-only repeatability audit independently verifies both real bias drift artifacts, frozen source subsets, identical intervention receipt fields, canonical timestamps, full feature matrices (rtol 1e-8, atol 1e-10), labels, eligibility and event times across five horizons, reports CSV byte hashes separately. No independent sample inflation or training. CI and real audit pending.

Repeatability initial workflow 48666172849 failed in the diagnostic implementation with KeyError cam0_subset_sha256 after both source inspections. The verified source audit returns combined cam0_imu_subset_sha256 and separate cam1_subset_sha256. Fix exact schema and add regression coverage for matching, mismatching and missing digest. This is not a measured numerical repeatability failure; tolerances, receipts and artifact IDs unchanged. Corrected real workflow pending.

### Final materialized corpus review automation candidate

#167 corrected real repeatability workflow 48667034971 and CI 48667034978 passed; merge 77ec02f4855e286101740fd6791a6dd19bac9dfe, artifact 16465820712 SHA-256 `bb4c5144d516b639068ea5926459daa58ae14d48e3cb9b9f25b6e5699b3de34c`. Both clean/degraded repeat matrices: 2258 timestamps each, exact numerical feature equality, zero label/eligibility disagreement, identical event times at all five horizons. Not independent trials. Matrix 48656955094 at 8/42 successful, zero failed, two active. Candidate automatically reviews materialized real corpus in existing workflow, revalidating all canonical hashes and exact registered identities, target counts, event concentration and per-partition/per-horizon signal support. Partial PR fixture explicitly blocked. Minimum review criteria chosen conservatively: both target classes and two event-positive source sequences per partition; these are necessary screening checks only, not statistical sufficiency or training permission. Full audit may report substantive blockers without treating them as code defects; all authorization flags remain false. Actual PR verification pending.
