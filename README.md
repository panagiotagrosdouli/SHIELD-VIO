# SHIELD-VIO

<p align="center">
  <strong>Estimator introspection, calibrated failure prediction, and protective navigation for visual–inertial autonomy</strong>
</p>

<p align="center">
  A reproducible research framework for detecting when visual–inertial state estimation is becoming unreliable,<br/>
  quantifying that risk, and protecting downstream navigation before localization failure becomes safety critical.
</p>

<p align="center">
  <a href="https://github.com/panagiotagrosdouli/SHIELD-VIO/actions"><img alt="CI" src="https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/workflows/ci.yml/badge.svg" /></a>
  <img alt="Python" src="https://img.shields.io/badge/Python-3.10%2B-blue" />
  <img alt="Version" src="https://img.shields.io/badge/version-0.2.0-2563eb" />
  <img alt="Status" src="https://img.shields.io/badge/status-research%20prototype-orange" />
  <img alt="Development evidence: six stereo pairs" src="https://img.shields.io/badge/EuRoC%20development-6%2F6%20pairs-blue" />
  <img alt="Development source verification: six of six" src="https://img.shields.io/badge/stereo%20sources-6%2F6%20verified-green" />
  <img alt="License" src="https://img.shields.io/badge/license-MIT-green" />
</p>

<p align="center">
  <strong>English</strong> · <a href="README_GR.md">Ελληνικά</a>
</p>

## Live ROS 2 simulation videos

[![Real ROS 2 Gazebo SLAM recording](https://raw.githubusercontent.com/panagiotagrosdouli/SHIELD-VIO/simulation-media/ros2-gazebo-slam-real-preview.mp4)](https://github.com/panagiotagrosdouli/SHIELD-VIO/blob/simulation-media/ros2-gazebo-slam-real.mp4)

[Real ROS 2 Gazebo SLAM MP4](https://github.com/panagiotagrosdouli/SHIELD-VIO/blob/simulation-media/ros2-gazebo-slam-real.mp4).

**Verified autonomous stereo-SLAM smoke (2026-12-14):** Nav2 completed a 1 m requested goal; independent Gazebo truth measured 0.921 m displacement, with 11 graph nodes and 460 moving command samples. [Passing CI run](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/49264479045) · [original video artifact](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/49264479045/artifacts/16738289957).

[![Actual successful autonomous navigation](https://raw.githubusercontent.com/panagiotagrosdouli/SHIELD-VIO/simulation-media/ros2-autonomous-preview.gif)](https://github.com/panagiotagrosdouli/SHIELD-VIO/blob/simulation-media/ros2-autonomous.mp4)

[Full successful navigation MP4](https://github.com/panagiotagrosdouli/SHIELD-VIO/blob/simulation-media/ros2-autonomous.mp4). This is a stereo-only engineering smoke, not proof of OpenVINS accuracy or protection efficacy.

Real EuRoC MH_02_easy diagnostic artifact [16738996957](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/49262083975/artifacts/16738996957) contains an intact RTAB-Map database with 150 stored nodes and 20 global loop constraints; optimized trajectory export failed. See [exploratory mission validation plan](docs/ros2/EXPLORATORY_MISSION_VALIDATION.md).

Actual screen recordings from Gazebo Harmonic, ROS 2 Jazzy, RViz2 and the SHIELD control panel. These are diagnostic runs, not generated animations or validated autonomous navigation.

| Live simulator and SLAM map | Nav2 goal and supervisor feedback |
|---|---|
| [![Actual Gazebo and RViz2 recording](https://raw.githubusercontent.com/panagiotagrosdouli/SHIELD-VIO/simulation-media/ros2-desktop-preview.gif)](https://github.com/panagiotagrosdouli/SHIELD-VIO/blob/simulation-media/ros2-desktop.mp4) | [![Actual Nav2 goal recording](https://raw.githubusercontent.com/panagiotagrosdouli/SHIELD-VIO/simulation-media/ros2-nav2-preview.gif)](https://github.com/panagiotagrosdouli/SHIELD-VIO/blob/simulation-media/ros2-nav2.mp4) |
| [Full MP4 (3:20)](https://github.com/panagiotagrosdouli/SHIELD-VIO/blob/simulation-media/ros2-desktop.mp4) · [original CI artifact](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/49262797168/artifacts/16739391570) | [Full MP4 (4:09)](https://github.com/panagiotagrosdouli/SHIELD-VIO/blob/simulation-media/ros2-nav2.mp4) · [original CI artifact](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/49263764641/artifacts/16740735232) |

The first run timed out during readiness; the second reached active Nav2 and sent a goal, but recorded no displacement and did not complete navigation. The GIFs are short excerpts of the original MP4 recordings. [Media publication workflow](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/workflows/publish-simulation-media.yml) stores the recordings independently of expiring Actions artifacts. [Native ROS 2 launch instructions](shield_vio/ros2/README.md).


<p align="center">
  <img src="assets/readme/shield_vio_research_overview.svg" alt="SHIELD-VIO research architecture" width="100%" />
</p>

> **Research question**  
> Can a visual–inertial estimator recognize loss of reliability early enough to protect downstream navigation, trigger recovery, and preserve meaningful confidence under degradation and domain shift?


## Research focus

SHIELD-VIO studies **early prediction of persistent localization failure**, rather than proposing a new state-of-the-art visual–inertial estimator. It combines causal estimator-health features, probabilistic prediction, calibration, distribution-shift monitoring and supervisory navigation protection.

The target is the probability that an observable failure begins in the future interval `(t, t + τ]`, conditional on health measurements available at or before time `t`. The frozen horizons are **0.5, 1, 2, 3 and 5 seconds**. Ground truth may support offline labeling and evaluation, but must not enter deployable predictor inputs.

See [paper scope](PAPER_SCOPE.md) and [frozen experimental design](docs/publication/EXPERIMENTAL_DESIGN_V1.md).

## Current evidence

Snapshot: **2026-12-10**. These are exploratory development results, not confirmatory comparisons. See [MASTER_PROGRESS.md](MASTER_PROGRESS.md) for historical details and [development source identity](docs/publication/development_stereo_cam1_identity.md) for source provenance.

### Stereo OpenVINS development corpus

| Evidence milestone | Verified result | Source |
|---|---|---|
| Recovered clean/noise corpus | 6/6 valid sequence pairs; 12 distinct runs | [Recovered matrix audit](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/48510951153) |
| Source receipt audit | 6/6 matched, zero blockers | [Receipt audit](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/48648761194) |
| New stereo source verification | 6/6 development fallback sources verified (cam0/IMU and cam1 hashes) | [MH_02](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/48644992321) · [Remaining five](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/48650264579) |
| Diversity timing feasibility | 42/42 proposed conditions pass on clean references | [Timing audit](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/48639761539) |
| New bias-drift pilot | Second attempt passed; one degraded event, zero clean events, all five pre-intervention checks passed | [Pilot run](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/48641252275) |
| Expanded matrix | Gated workflow merged; launch requested, subject to independent artifact verification | [PR #158](https://github.com/panagiotagrosdouli/SHIELD-VIO/pull/158) |

**Observed V3 failure targets at the 2 s prediction horizon:**

| Partition | Registered sequences | Eligible positive windows | Eligible negative windows | Labeled failure events |
|---|---|---:|---:|---:|
| Train | MH_02_easy, V1_01_easy | 120 | 5,565 | 3 |
| Calibration | MH_03_medium, V1_02_medium | 80 | 4,987 | 2 |
| Validation | V2_01_easy, V2_02_medium | 120 | 5,917 | 3 |
| **Descriptive total** | **6** | **320** | **16,469** | **8** |

All eight events and all positive windows occur in the noise condition; the clean runs contain no primary events. The 16,789 eligible windows are temporally correlated, not independent samples. The original matrix had a V1_02 stereo pairing failure; a separately audited recovery replaced only that pair in the derived corpus ([original run](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/48503753343), [recovery](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/48508011321)). Sensor-clock reconstruction does not preserve original recorder arrival times, and fallback checksum verification does not establish ETH archive identity.

### Earlier smoke and diagnostic results

| Experiment | Result | Interpretation |
|---|---|---|
| Synthetic scenarios and numerical tests | Executable pipeline and CI evidence | Controlled software validation |
| Pinned OpenVINS replay, EuRoC MH_01_easy | ATE RMSE 0.09214 m; translational RPE RMSE 0.01628 m (one-sample delta) | One non-confirmatory sequence; zero primary failure events, discrimination undefined |
| Internal stereo ESKF, paired EuRoC MH_01_easy | ATE RMSE 759.32 m; translational RPE RMSE 1.081 m | Divergent estimator; accuracy not validated |
| Internal stereo ESKF, 5× measurement standard deviation replay | ATE RMSE 4,859.95 m | Diagnostic sensitivity result; not an improvement |

Sources: [OpenVINS replay](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/45382473608), [paired internal estimator replay](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/45487903596). The runs use different estimator configurations and are not a controlled head-to-head performance comparison. No real-data failure-prediction superiority, calibration generalization, or protective-utility claim is established.

## Development expansion plan

The registered [diversity design](configs/paper/stereo_diversity_plan.yaml) crosses six development sequences with seven IMU perturbations: four noise conditions (including a repeated high-noise setting with a distinct seed), bias drift, scale factor and axis failure. Each of the train, calibration and validation partitions has 14 proposed conditions. The common episode onset is 60 or 65 s, with a duration of 10 or 15 s. These schedules were checked against clean references, not optimized on degraded outcomes. They are exploratory, not a full factorial design.

```mermaid
flowchart LR
    A[6 verified stereo sources] --> B[7 registered IMU conditions]
    B --> C[42 timing-feasible conditions]
    C --> D[Bounded bias-drift pilot]
    D -->|Successful replay and review required| E[42 paired replay jobs]
    E --> F[Corpus integrity and event-diversity review]
    F -->|Separate authorization required| G[Predictor development]
```

The parameterized replay implementation is merged ([PR #154](https://github.com/panagiotagrosdouli/SHIELD-VIO/pull/154)); the bounded pilot passed on its second attempt (one degraded event 4.32 s after injection, zero clean events, zero pre-intervention feature/label disagreements at all five horizons). The [gated expansion workflow](.github/workflows/openvins-diversity-matrix.yml) permits at most two concurrent jobs and up to 84 clean/degraded estimator executions. Repeated clean controls are not independent replicates. The first pilot is not counted twice. Real failure-prediction training, probability calibration, held-out evaluation and H1–H5 conclusions remain unauthorized or unestablished.

## Architecture

```mermaid
flowchart TD
    A[Camera and IMU] --> B[Internal ESKF or external estimator]
    B --> C[Causal health representation]
    C --> D[Multi-horizon failure prediction]
    D --> E[Probability calibration and risk bounds]
    C --> F[Domain-shift monitoring]
    E --> G[Supervisory navigation shield]
    F --> G
    G --> H[Navigation intervention or recovery request]
    B --> I[Offline observable failure labels]
    J[Ground truth when available] --> I
    I --> K[Offline evaluation]
    D --> K
```

The diagram describes the research architecture; not every path has been jointly validated on real data.

| Layer | Implemented research components |
|---|---|
| Estimator | 15-state error-state EKF, bias-aware IMU preintegration, visual rotation and stereo-PnP updates; external OpenVINS adapter |
| Health | Timestamped visual, inertial and estimator diagnostics, causal history, missingness and source timestamps |
| Failure targets | Observable persistent events, future-horizon labels and censoring of incomplete observability |
| Prediction | Heuristic and logistic baselines, split-aware development and held-out evaluation infrastructure |
| Calibration and shift | Platt calibration, calibration metrics, split-conformal scalar bounds, rolling shift states |
| Protection | Stateful supervisory policy with hysteresis, dwell time, speed scaling, halt and recovery requests |
| Evaluation | Synthetic degradations, trajectory metrics, grouped evaluation infrastructure and provenance manifests |

<p align="center"><img src="assets/readme/degradation_failure_timeline.svg" alt="Conceptual degradation and failure timeline" width="95%" /></p>

## Scientific formulation

The nominal state comprises position, velocity, orientation, accelerometer bias and gyroscope bias. The local ESKF error state has 15 dimensions. Innovation consistency is monitored with NIS; when suitable ground truth is available, NEES can be evaluated offline. Raw diagnostic scores, calibrated probabilities and conformal bounds are distinct quantities.

The primary target is:

```math
r_\tau(t)=P(T_f\in(t,t+\tau]\mid\mathcal H_t).
```

Here the health history contains only information available by time t. The target builder excludes the current frame from the future interval and respects observability gaps. See [mathematical formulation](docs/MATHEMATICAL_FORMULATION.md), [failure definition](FAILURE_DEFINITION.md) and [health schema](docs/publication/HEALTH_SCHEMA.md).

<p align="center"><img src="assets/readme/failure_prediction_pipeline.svg" alt="Conceptual failure prediction pipeline" width="92%" /></p>

## Confirmatory research protocol

| Hypothesis under test | Primary endpoint |
|---|---|
| H1: Health history provides early warning | Median event lead time at a fixed false-alarm constraint |
| H2: Multi-signal features improve discrimination | Paired AUPRC difference |
| H3: Calibration improves probabilistic reliability | Paired Brier score difference |
| H4: Shift awareness limits overconfidence | False-negative rate and calibration error under shift |
| H5: Stateful protection improves safety–utility trade-offs | Unsafe localization-dependent exposure at matched mission completion |

The frozen protocol selects the operating point on validation data at no more than 0.2 false alarms per minute. Complete sequence–estimator–condition–seed runs, not individual frames, are experimental replicates. Training, calibration, validation and held-out test data must remain separate. Confirmatory evidence requires both EuRoC and TUM-VI, at least 20 independent test sequence–degradation units, stored artifacts and grouped paired inference.

See [configuration](configs/paper/confirmatory_experiment_v1.yaml), [split policy](DATASET_SPLITS.md), [baseline matrix](BASELINE_MATRIX.md), [ablation plan](ABLATION_PLAN.md) and [claim–evidence matrix](CLAIM_EVIDENCE_MATRIX.md).

## Synthetic evidence

<p align="center"><img src="assets/readme/evidence/trajectory_evidence.svg" alt="Synthetic trajectory evidence" width="48%" /> <img src="assets/readme/evidence/estimator_health_evidence.svg" alt="Synthetic health evidence" width="48%" /></p>

These pinned panels describe deterministic synthetic runs only. They are not evidence of real-world calibration, physical safety or competitive estimator accuracy.

## Installation

Requirements:

- Python 3.10 or newer;
- NumPy, Matplotlib, PyYAML, Pillow, and OpenCV;
- optional development tools supplied by the `dev` extra.

```bash
git clone https://github.com/panagiotagrosdouli/SHIELD-VIO.git
cd SHIELD-VIO
python -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e '.[dev]'
```

Windows PowerShell activation:

```powershell
.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
```

## Reproduce the validated synthetic pipeline

Run the complete workflow:

```bash
python scripts/run_all.py
```

Run static checks and tests:

```bash
ruff check shield_vio scripts tests
black --check .
pytest -q
```

Generate evidence panels from executable artifacts:

```bash
python scripts/run_synthetic_demo.py --out results/synthetic_demo --seed 7
python scripts/generate_readme_evidence.py \
  --results results/synthetic_demo \
  --output assets/readme/evidence
```

Run repeated scenarios:

```bash
python scripts/run_scenario_suite.py --num-seeds 20 --output results/scenario_suite
```

### Paper protocol and first public-data slice

The frozen paper scope, observable failure definition, split policy, baseline matrix,
experiment protocol, ablation plan, reproducibility checklist, manuscript outline, and
implementation roadmap are maintained in the ten root-level research documents beginning
with [`PAPER_SCOPE.md`](PAPER_SCOPE.md) and [`CLAIM_EVIDENCE_MATRIX.md`](CLAIM_EVIDENCE_MATRIX.md).

After downloading a real EuRoC sequence in its standard `mav0` layout, run the estimator and
the first failure-prediction slice with:

```bash
python scripts/run_euroc.py data/euroc/MH_01_easy \
  --output results/real_euroc/MH_01_easy/opencv_rotation \
  --opencv-rotation
python scripts/run_paper_vertical_slice.py \
  --run-dir results/real_euroc/MH_01_easy/opencv_rotation \
  --sequence-root data/euroc/MH_01_easy \
  --output results/real_euroc/MH_01_easy/paper_vertical_slice \
  --config configs/paper/vertical_slice_smoke.yaml
```

This command emits standardized causal health features, observable future-failure targets,
three heuristic baselines, logistic and Platt-calibrated predictions, metrics, vector figures,
source tables, and a complete manifest. It is explicitly labeled `PUBLIC_DATASET_SMOKE`: one
real sequence with analytic synthetic train/calibration/validation data verifies execution but
does not confirm H1-H5.


### Reproduce the development design (no replay or fitting)

```bash
python -m scripts.plan_stereo_diversity --output results/diversity_plan.json
```

The planner enumerates the 42 registered sequence–episode combinations without downloading data, running an estimator or training a model. The real recovered-corpus audit and bounded pilot run through GitHub Actions; their links above identify retained evidence, not an instruction to open held-out data.

## Repository guide

| Path | Purpose |
|---|---|
| `shield_vio/estimation/`, `backends/`, `preintegration/` | Internal state estimation |
| `shield_vio/features/`, `vision/`, `frontend/` | Visual tracking and geometry |
| `shield_vio/health/`, `evaluation/` | Causal features, labels and metrics |
| `shield_vio/experiments/` | Estimator adapters and experimental orchestration |
| `shield_vio/failure_detection/`, `calibration_metrics/`, `domain_shift/` | Risk and uncertainty research |
| `shield_vio/navigation/`, `safety/` | Supervisory intervention |
| `scripts/`, `configs/`, `tests/` | Executable protocols and regression checks |
| `docs/publication/` | Publication-facing design and evidence |
| `.github/workflows/` | CI and public-data replay workflows |

For external replay, see the [original OpenVINS smoke workflow](.github/workflows/openvins-real-euroc.yml), [stereo development replay](.github/workflows/openvins-stereo-development.yml), [bounded diversity pilot](.github/workflows/openvins-diversity-pilot.yml), and [read-only recovered matrix audit](.github/workflows/recovered-stereo-matrix-audit.yml). For detailed implementation status and remaining work, see [MASTER_PROGRESS.md](MASTER_PROGRESS.md).

## Optional ROS 2 stereo SLAM (experimental)

The [ROS 2 research interface](shield_vio/ros2/README.md#real-stereo-slam-extension-rtab-map-experimental)
includes a separate RTAB-Map stereo SLAM launch, calibrated EuRoC ROS 2 replay,
graph/loop evidence recording and matched offline metric evaluation. External
VIO odometry is supported through a documented interface. This extension has
not yet established real-data SLAM accuracy, live OpenVINS integration or
physical safety; the frozen VIO failure-prediction protocol is unchanged.

## Experimental live OpenVINS / Nav2 mission

A separate [ROS 2 mission extension](shield_vio/ros2/README.md#live-visualinertial-autonomous-mission-experimental)
provides live Gazebo, native OpenVINS subscriber, RTAB-Map, Nav2, scheduled sensor
faults and matched supervisory-control experiments. Its heuristic policy is
not the frozen calibrated SHIELD-VIO predictor. Runtime, loop closures,
recovery, and protection efficacy remain unverified until artifacts pass review.

## Limitations and next steps

- Diagnose and resolve internal estimator divergence on designated development data.
- Validate the new bias-drift pilot, review the gated expansion, and execute the proposed diversity matrix only after the pilot passes.
- Assess event diversity, condition confounding, censoring and sequence-level statistical adequacy before authorizing real-data predictor fitting; freeze predictors and calibration before held-out evaluation.
- Complete confirmatory multi-sequence EuRoC and TUM-VI evaluation, closest-prior-art comparisons, ablations and distribution-shift tests.
- Evaluate protection in estimator-error-coupled closed-loop scenarios at matched mission completion.
- Validate runtime, ROS 2 integration and physical platforms separately.

SHIELD-VIO is a research prototype, not a certified safety controller or production VIO system. Conformal coverage is assumption-dependent; arbitrary domain shift does not preserve it. Do not rely on this software as a standalone physical safety mechanism.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Contributions should preserve causal feature provenance, split integrity, units and frame conventions, reproducible configurations and explicit evidence boundaries.

## Citation

```bibtex
@misc{grosdouli2026shieldvio,
  title  = {SHIELD-VIO: Estimator Introspection, Calibrated Failure Prediction, and Protective Navigation for Visual--Inertial Autonomy},
  author = {Grosdouli, Panagiota},
  year   = {2026},
  note   = {Open-source research prototype; synthetic and exploratory EuRoC development evidence},
  url    = {https://github.com/panagiotagrosdouli/SHIELD-VIO}
}
```

## License

Released under the MIT License.


### Native ROS 2 Jazzy launch
On Ubuntu 24.04, clone into a colcon workspace's `src/` directory, install
simulation dependencies with `bash src/SHIELD-VIO/scripts/install_live_simulation.sh stereo`,
then from the workspace root:

```bash
source /opt/ros/jazzy/setup.bash
colcon build --packages-select shield_vio
source install/setup.bash
ros2 launch shield_vio simulation.launch.py
```

This opens real Gazebo, RViz2 and the SHIELD panel, using the stereo frontend
by default. See [ROS 2 documentation](shield_vio/ros2/README.md) for the
optional OpenVINS workspace, headless missions and evidence limitations.


### Indoor navigation research profile (experimental)

An opt-in two-room Gazebo scene adds structured visual features, doorways, a
moving obstacle, a repeat-visit route, selectable visual/IMU faults, a live
heuristic-health dashboard and matched baseline/SHIELD engineering experiments.

```bash
ros2 launch shield_vio simulation.launch.py scene:=indoor
```

See [indoor simulation instructions](docs/ros2/INDOOR_SIMULATION.md). Runtime
success requires new smoke evidence; stereo-only navigation is not fused VIO,
and the supervisor still does not use a validated calibrated predictor.
