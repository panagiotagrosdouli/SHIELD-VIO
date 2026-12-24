from __future__ import annotations

import csv
import json
from pathlib import Path

import numpy as np
import pytest

from shield_vio.backends.base import EstimatorState
from shield_vio.backends.correlation_aware_eskf import CorrelationAwareESKFBackend
from shield_vio.backends.eskf import ESKFBackend
from shield_vio.datasets.euroc import CameraFrame, ImuSample, SynchronizedFrame
from shield_vio.experiments.euroc_runner import (
    evaluate_run_artifacts,
    load_runner_trajectory,
    run_synchronized_frames,
)
from shield_vio.experiments.visual_measurements import LinearVisualMeasurement, RelativePoseMeasurement


def _sample(timestamp_ns: int) -> ImuSample:
    return ImuSample(
        timestamp_ns=timestamp_ns,
        timestamp_s=timestamp_ns * 1e-9,
        angular_velocity_rad_s=np.zeros(3),
        linear_acceleration_m_s2=np.array([0.0, 0.0, 9.81]),
    )


class _SyntheticVisualProvider:
    @property
    def name(self) -> str:
        return "synthetic_linear"

    def measure(
        self, packet: SynchronizedFrame, state: EstimatorState
    ) -> LinearVisualMeasurement:
        matrix = np.zeros((3, state.covariance.shape[0]))
        matrix[:, :3] = np.eye(3)
        return LinearVisualMeasurement(
            residual=np.zeros(3),
            measurement_matrix=matrix,
            measurement_covariance=np.eye(3) * 0.01,
            detected_features=80,
            tracked_features=60,
            correspondence_count=50,
            inlier_count=40,
            status="accepted",
        )


class _VisualLifecycleProvider(_SyntheticVisualProvider):
    def __init__(self) -> None:
        self.prior_positions: list[np.ndarray] = []
        self.posterior_positions: list[np.ndarray] = []

    def measure(
        self, packet: SynchronizedFrame, state: EstimatorState
    ) -> LinearVisualMeasurement:
        self.prior_positions.append(state.position.copy())
        matrix = np.zeros((3, state.covariance.shape[0]))
        matrix[:, :3] = np.eye(3)
        return LinearVisualMeasurement(
            residual=np.array([1.0, 0.0, 0.0]),
            measurement_matrix=matrix,
            measurement_covariance=np.eye(3) * 0.01,
            status="accepted",
        )

    def on_state_updated(
        self, packet: SynchronizedFrame, state: EstimatorState
    ) -> None:
        self.posterior_positions.append(state.position.copy())


def _packets(tmp_path: Path) -> list[SynchronizedFrame]:
    return [
        SynchronizedFrame(
            frame=CameraFrame(20, 20e-9, tmp_path / "0.png"),
            imu_samples=(_sample(10), _sample(20)),
        ),
        SynchronizedFrame(
            frame=CameraFrame(40, 40e-9, tmp_path / "1.png"),
            imu_samples=(_sample(30), _sample(40)),
        ),
    ]


def test_runner_exports_trajectory_health_and_manifest(tmp_path: Path) -> None:
    summary = run_synchronized_frames(_packets(tmp_path), tmp_path / "results")

    assert summary.backend == "eskf"
    assert summary.camera_frames == 2
    assert summary.imu_samples == 3
    assert summary.trajectory_rows == 2
    assert summary.metrics_path is None
    assert summary.visual_provider is None
    assert summary.visual_measurements == 0

    output = tmp_path / "results"
    assert (output / "trajectory.csv").is_file()
    assert (output / "health.csv").is_file()
    assert (output / "experiment_manifest.json").is_file()
    assert not (output / "visual_updates.csv").exists()

    with (output / "trajectory.csv").open(encoding="utf-8") as stream:
        trajectory = list(csv.DictReader(stream))
    assert len(trajectory) == 2
    assert trajectory[-1]["state_timestamp_ns"] == "40"

    with (output / "health.csv").open(encoding="utf-8") as stream:
        health = list(csv.DictReader(stream))
    assert health[-1]["tracking_status"] == "tracking"
    assert health[-1]["propagated_imu_samples"] == "3"

    manifest = json.loads((output / "experiment_manifest.json").read_text(encoding="utf-8"))
    assert manifest["schema_version"] == 3
    assert manifest["experiment"] == "euroc_vio"
    assert manifest["artifacts"]["trajectory"] == "trajectory.csv"
    assert "metrics" not in manifest["artifacts"]
    assert "visual_updates" not in manifest["artifacts"]


def test_runner_fuses_visual_measurements_and_exports_diagnostics(tmp_path: Path) -> None:
    output = tmp_path / "visual-results"
    summary = run_synchronized_frames(
        _packets(tmp_path), output, visual_provider=_SyntheticVisualProvider()
    )

    assert summary.visual_provider == "synthetic_linear"
    assert summary.visual_measurements == 2
    with (output / "visual_updates.csv").open(encoding="utf-8") as stream:
        updates = list(csv.DictReader(stream))
    assert len(updates) == 2
    assert updates[-1]["status"] == "accepted"
    assert updates[-1]["inlier_ratio"] == "0.8"
    assert float(updates[-1]["innovation_nis"]) == 0.0

    manifest = json.loads((output / "experiment_manifest.json").read_text(encoding="utf-8"))
    assert manifest["visual_provider"] == "synthetic_linear"
    assert manifest["visual_measurements"] == 2
    assert manifest["artifacts"]["visual_updates"] == "visual_updates.csv"

def test_runner_notifies_visual_provider_after_posterior_update(tmp_path: Path) -> None:
    provider = _VisualLifecycleProvider()
    run_synchronized_frames(
        _packets(tmp_path), tmp_path / "visual-lifecycle", visual_provider=provider
    )

    assert len(provider.prior_positions) == 2
    assert len(provider.posterior_positions) == 2
    first_update = provider.posterior_positions[0] - provider.prior_positions[0]
    assert np.linalg.norm(first_update) > 0.05


def test_runner_rejects_stream_without_imu(tmp_path: Path) -> None:
    packet = SynchronizedFrame(
        frame=CameraFrame(20, 20e-9, tmp_path / "0.png"),
        imu_samples=(),
    )

    try:
        run_synchronized_frames([packet], tmp_path / "results")
    except ValueError as error:
        assert "no IMU samples" in str(error)
    else:
        raise AssertionError("Expected ValueError")


def test_evaluate_run_artifacts_writes_ate_and_rpe(tmp_path: Path) -> None:
    output = tmp_path / "results"
    output.mkdir()
    trajectory_path = output / "trajectory.csv"
    with trajectory_path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["frame_timestamp_ns", "state_timestamp_ns", "px", "py", "pz"])
        for index in range(4):
            timestamp_ns = 1_000_000_000 + index * 1_000_000_000
            writer.writerow([timestamp_ns, timestamp_ns, index, 0.0, 0.0])

    sequence = tmp_path / "MH_01_easy"
    ground_truth = sequence / "mav0" / "state_groundtruth_estimate0"
    ground_truth.mkdir(parents=True)
    with (ground_truth / "data.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["#timestamp", "p_RS_R_x", "p_RS_R_y", "p_RS_R_z"])
        for index in range(4):
            timestamp_ns = 1_000_000_000 + index * 1_000_000_000
            writer.writerow([timestamp_ns, index, 0.0, 0.0])

    loaded = load_runner_trajectory(trajectory_path)
    assert loaded.timestamps.tolist() == [0.0, 1.0, 2.0, 3.0]

    metrics = evaluate_run_artifacts(sequence, output, max_gap=0.1)

    assert metrics["associated_samples"] == 4
    assert metrics["ate_rmse_m"] < 1e-12
    assert metrics["rpe_translation_rmse_m"] < 1e-12
    written = json.loads((output / "metrics.json").read_text(encoding="utf-8"))
    assert written == metrics


def test_evaluate_run_artifacts_preserves_late_start_timestamp_alignment(
    tmp_path: Path,
) -> None:
    output = tmp_path / "late-results"
    output.mkdir()
    trajectory_path = output / "trajectory.csv"
    with trajectory_path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["frame_timestamp_ns", "state_timestamp_ns", "px", "py", "pz"])
        # Estimator starts two seconds after the public GT timeline begins.
        for index in range(3):
            timestamp_ns = 3_000_000_000 + index * 1_000_000_000
            writer.writerow([timestamp_ns, timestamp_ns, index + 2, 0.0, 0.0])

    sequence = tmp_path / "MH_late"
    ground_truth = sequence / "mav0" / "state_groundtruth_estimate0"
    ground_truth.mkdir(parents=True)
    with (ground_truth / "data.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["#timestamp", "p_RS_R_x", "p_RS_R_y", "p_RS_R_z"])
        for index in range(5):
            timestamp_ns = 1_000_000_000 + index * 1_000_000_000
            writer.writerow([timestamp_ns, index, 0.0, 0.0])

    metrics = evaluate_run_artifacts(sequence, output, max_gap=0.1)

    assert metrics["associated_samples"] == 3
    assert metrics["ate_rmse_m"] < 1e-12
    assert metrics["rpe_translation_rmse_m"] < 1e-12


class _RelativeProvider:
    name = "fixture_relative_pose"
    relative_pose = True

    def __init__(self) -> None:
        self.calls = 0

    def measure(self, packet, state):
        self.calls += 1
        if self.calls == 1:
            return None
        return RelativePoseMeasurement(np.zeros(3), np.eye(3), np.eye(6) * 0.01)


def test_runner_relative_backend_clones_and_fuses(tmp_path: Path) -> None:
    output = tmp_path / "relative"
    backend = CorrelationAwareESKFBackend()
    summary = run_synchronized_frames(
        _packets(tmp_path), output, backend=backend, visual_provider=_RelativeProvider()
    )
    assert summary.backend == "correlation_aware_eskf"
    assert summary.visual_measurements == 1
    assert backend.joint_covariance().shape == (21, 21)
    with (output / "visual_updates.csv").open(encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    assert rows[0]["status"] == "accepted"
    assert float(rows[0]["innovation_nis"]) == pytest.approx(0.0)


def test_relative_backend_requires_compatible_provider(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="relative pose provider"):
        run_synchronized_frames(
            _packets(tmp_path), tmp_path / "invalid", backend=CorrelationAwareESKFBackend()
        )


def test_gravity_initialization_excludes_prefix_frames(tmp_path: Path) -> None:
    packets = [
        SynchronizedFrame(
            frame=CameraFrame(i * 10_000_000, i * 0.01, tmp_path / f"{i}.png"),
            imu_samples=(_sample(i * 10_000_000),),
        )
        for i in range(1, 13)
    ]
    output = tmp_path / "causal"
    summary = run_synchronized_frames(
        packets, output, gravity_alignment_window=10,
        visual_provider=_SyntheticVisualProvider(),
    )
    assert summary.trajectory_rows == 3
    assert summary.visual_measurements == 3
    assert summary.imu_samples == 2
    for filename in ("trajectory.csv", "health.csv", "visual_updates.csv"):
        with (output / filename).open(encoding="utf-8") as stream:
            rows = list(csv.DictReader(stream))
        assert [int(row["frame_timestamp_ns"]) for row in rows] == [
            100_000_000, 110_000_000, 120_000_000,
        ]
    with (output / "trajectory.csv").open(encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    assert [int(row["state_timestamp_ns"]) for row in rows] == [
        100_000_000, 110_000_000, 120_000_000,
    ]
    np.testing.assert_allclose(
        [[float(row[key]) for key in ("px", "py", "pz")] for row in rows],
        0.0, atol=1e-8,
    )


def test_gravity_initialization_rejects_insufficient_prefix(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="Not enough IMU samples"):
        run_synchronized_frames(
            _packets(tmp_path), tmp_path / "short", gravity_alignment_window=10,
        )


def test_runner_stationary_bias_opt_in(tmp_path: Path) -> None:
    bias = np.array([0.02, -0.01, 0.03])
    packets = [
        SynchronizedFrame(
            frame=CameraFrame(i * 10_000_000, i * 0.01, tmp_path / f"{i}.png"),
            imu_samples=(ImuSample(
                timestamp_ns=i * 10_000_000,
                timestamp_s=i * 0.01,
                angular_velocity_rad_s=bias.copy(),
                linear_acceleration_m_s2=np.array([0.0, 0.0, 9.81]),
            ),),
        )
        for i in range(1, 21)
    ]
    backend = ESKFBackend()
    summary = run_synchronized_frames(
        packets, tmp_path / "bias", backend=backend,
        gravity_alignment_window=10, estimate_stationary_gyro_bias=True,
    )
    assert summary.trajectory_rows == 11
    np.testing.assert_allclose(backend.snapshot().gyro_bias, bias, atol=1e-12)
    np.testing.assert_allclose(backend.snapshot().orientation_wxyz, [1, 0, 0, 0], atol=1e-8)
    np.testing.assert_allclose(backend.snapshot().position, 0, atol=1e-8)


def test_runner_bias_requires_stationary_window(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="requires a gravity alignment window"):
        run_synchronized_frames(
            _packets(tmp_path), tmp_path / "invalid-bias",
            estimate_stationary_gyro_bias=True,
        )
