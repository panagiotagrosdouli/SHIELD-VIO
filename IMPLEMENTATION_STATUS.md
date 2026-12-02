# SHIELD-VIO implementation and verification status

**Audit date:** 2026-12-02 (Europe/Athens)  
**Source base:** `main` at `bd99a11` (local changes are uncommitted on `codex/eskf-covariance-audit`).  
**Evidence rule:** this file separates code presence, software tests, and executed experiments. No result below turns an external-backend run into validation of the internal estimator.

## Verified in this checkout

| Area | State | Evidence and limits |
|---|---|---|
| ESKF attitude covariance reset | Implemented and unit-tested | Both Python 15-state ESKF update paths now transport covariance through the SO(3) right Jacobian after right-multiplicative attitude injection. A finite-difference test checks the Jacobian; an update test checks the full covariance transform and PSD. This is a consistency correction, not a demonstrated trajectory-accuracy fix. |
| Rotation error metric near identity | Implemented and regression-tested | The primary observable rotation RPE now uses `atan2` of skew and trace terms. The prior `arccos(trace)` calculation produced a small nonzero error for identical rotations under floating-point roundoff. |
| Core test suite | Passed | `.venv/bin/python -m pytest -q`: **324 passed, 1 skipped** on Python 3.12.16 with the project development dependencies installed. |
| Ruff | Passed | `.venv/bin/ruff check shield_vio scripts tests`: **All checks passed**. |
| Black repository check | Fails | `.venv/bin/black --check .` reports **162 files would be reformatted**. This audit did not format the entire existing codebase because that would create a broad unrelated change. |
| Existing research protocol and evidence | Preserved | Dataset split/configuration files and archived benchmark artifacts were not modified. The frozen experiment configuration remains the source of truth for future confirmatory runs. |

## Requested system areas

| Area | Classification | Current finding |
|---|---|---|
| Internal stereo ESKF divergence | **Observed and unresolved** | Existing archived `MH_01_easy` development replays remain divergent. `MASTER_PROGRESS.md` reports 759.3166 m ATE RMSE and 1.081107 m one-sample translational RPE for the original stereo ESKF, and 157.8735 m / 0.415098 m for an experimental correlation-aware variant. These are one-sequence, non-confirmatory development results. No EuRoC trajectory was rerun for this change; no fix to estimator accuracy is claimed. |
| Frames, calibration, synchronization, preintegration, covariance | **Partially implemented and tested; diagnosis incomplete** | The repository already has frame/convention audits, calibrated stereo geometry, timestamp association checks, IMU propagation/preintegration tests, NIS and covariance diagnostics, and correlation-aware stereo updates. The new tangent-space covariance reset closes one mathematical gap. Raw dataset re-analysis, camera–IMU offset sweeps, independent calibration verification, and real-data NIS/NEES assessment remain pending. |
| OpenVINS external backend | **Implemented; prior replay evidence exists** | The repository includes a pinned OpenVINS adapter/workflow and an archived `MH_01_easy` smoke run. Its result is external-backend evidence only and does not validate the internal ESKF. This checkout did not rerun OpenVINS. |
| ROS 2 Jazzy packages and runtime interfaces | **Pending** | No native ROS 2 package manifests, Jazzy launch files, C++17 nodes, `rclpy` nodes, or TF2/odometry integration were present in the checkout at audit start. |
| Gazebo Harmonic mobile robot and degradation simulation | **Pending** | No Gazebo world/robot package or executed simulator run was present. Existing Python degradation tools are not a Gazebo experiment. |
| Nav2 supervisor integration | **Partially implemented in Python; ROS/physical integration pending** | Existing stateful shield and closed-loop research logic are covered by Python tests. Nav2 actions/services, recovery behavior execution, and matched mission-completion experiments have not been integrated or run here. |
| Degradation scenarios | **Partially implemented** | Existing Python/synthetic scenarios and prior IMU degradation pilot evidence are retained. The complete requested camera, illumination, timing, bias, noise, and Gazebo matrix has not been run as a unified experiment. |
| Frozen EuRoC and TUM-VI protocol | **Infrastructure exists; completion pending** | Split and protocol documents/configs exist. A complete multi-sequence, sequence-disjoint confirmatory run across both datasets has not been completed. |
| Prediction, consistency, navigation metrics | **Metrics implemented; confirmatory evidence pending** | The repository contains trajectory, NIS/NEES-related, failure prediction, calibration, warning/event, and closed-loop metric code. This audit created no new benchmark results, figures, or recordings. The archived smoke sample is single-class at relevant horizons, so predictive discrimination is undefined there. |
| Docker, launch, RViz2, CI, benchmark scripts | **Partial / pending** | Python CI and benchmark scripts exist. Docker configuration, native ROS launch files, RViz2 configuration, and ROS/Gazebo integration jobs are absent. |

## Environment and execution limits

The checkout contains no EuRoC or TUM-VI data under `datasets/`. These tools were unavailable: `colcon`, `ros2`, `gz`, and `docker`. Therefore this audit could not compile ROS 2 packages, run Gazebo Harmonic, perform Nav2 integration, execute a new public-dataset benchmark, or record a physical/simulation demonstration. No figures or recordings were generated from unexecuted experiments.

The `colcon build`, ROS launch, and simulator commands requested for final system acceptance are consequently **not verified**. Their absence is a pending implementation/runtime limitation, not a successful test result.

## Reproduction commands

From the repository root, install the Python development environment and reproduce the software checks:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e '.[dev]'
.venv/bin/python -m pytest -q
.venv/bin/ruff check shield_vio scripts tests
```

The repository-wide formatter audit is also reproducible and currently returns nonzero:

```bash
.venv/bin/black --check .
```

The focused SO(3) and ESKF regressions can be rerun with:

```bash
.venv/bin/python -m pytest -q \
  tests/test_eskf_covariance_reset.py \
  tests/test_eskf_imu_jacobian.py \
  tests/test_correlation_aware_eskf.py \
  tests/test_stochastic_cloning.py
```

To run a real-data smoke only when an independently provenance-checked EuRoC `mav0` sequence is available, follow the frozen recipe in `EXPERIMENT_PROTOCOL.md` and `configs/paper/confirmatory_experiment_v1.yaml`. The existing one-sequence commands in `README.md` are explicitly non-confirmatory and must not be relabeled as the frozen multi-sequence result.

## Acceptance blockers

1. Re-run predeclared frame, gravity, IMU preintegration, time association, stereo calibration, and covariance/NIS/NEES diagnostics on the designated development data; inspect raw residuals and preserve failed outputs.
2. Resolve and independently reproduce internal stereo estimator accuracy before calling it operationally validated.
3. Implement and build the native Jazzy ROS 2 packages, then execute launch-level tests in a Jazzy environment.
4. Implement the Harmonic robot/world/degradation configuration, Nav2 supervisor wiring, and paired protected/unprotected missions at matched completion.
5. Execute the frozen, sequence-disjoint EuRoC and TUM-VI protocol with stored inputs, outputs, manifests, and grouped inference.
6. Add the reproducible container, RViz2 setup, and simulator/ROS CI; clean up the existing repository-wide Black failures or narrow the formatting gate with an agreed policy.

Until those gates are met, SHIELD-VIO remains research software. It is not a validated production VIO system or a safety-guaranteed navigation controller.
