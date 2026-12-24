"""End-to-end EuRoC propagation, visual fusion, evaluation, and artifact export."""
from __future__ import annotations

import csv
import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable

import numpy as np

from shield_vio.backends.base import EstimatorBackend, EstimatorHealth, EstimatorState
from shield_vio.backends.eskf import ESKFBackend
from shield_vio.backends.correlation_aware_eskf import CorrelationAwareESKFBackend
from shield_vio.datasets.euroc import (
    SynchronizedFrame,
    read_camera_frames,
    read_imu_samples,
    synchronize_camera_and_imu,
)
from shield_vio.evaluation.euroc import (
    TimestampedTrajectory,
    associate_ground_truth,
    load_euroc_ground_truth,
)
from shield_vio.evaluation.metrics import ate, rpe
from shield_vio.experiments.visual_measurements import RelativePoseMeasurement, VisualMeasurementProvider


@dataclass(frozen=True)
class EuRoCRunSummary:
    backend: str
    camera_frames: int
    imu_samples: int
    trajectory_rows: int
    output_dir: str
    metrics_path: str | None = None
    visual_provider: str | None = None
    visual_measurements: int = 0


def _state_row(frame_timestamp_ns: int, state: EstimatorState) -> list[object]:
    return [
        frame_timestamp_ns,
        state.timestamp_ns,
        *state.position.tolist(),
        *state.velocity.tolist(),
        *state.orientation_wxyz.tolist(),
        *state.accel_bias.tolist(),
        *state.gyro_bias.tolist(),
    ]


def _health_row(frame_timestamp_ns: int, health: EstimatorHealth) -> list[object]:
    return [
        frame_timestamp_ns,
        health.timestamp_ns,
        health.initialized,
        health.tracking_status,
        health.propagated_imu_samples,
        health.covariance_trace,
        health.covariance_condition_number,
        "" if health.innovation_nis is None else health.innovation_nis,
        "" if health.covariance_min_eigenvalue is None else health.covariance_min_eigenvalue,
        "" if health.covariance_symmetry_error is None else health.covariance_symmetry_error,
        ""
        if health.terminal_tracking_loss_observable is None
        else int(health.terminal_tracking_loss_observable),
        "" if health.reset_event is None else int(health.reset_event),
        "" if health.relocalization_event is None else int(health.relocalization_event),
    ]


def _write_manifest(summary: EuRoCRunSummary, destination: Path) -> None:
    artifacts = {"trajectory": "trajectory.csv", "health": "health.csv"}
    if summary.metrics_path is not None:
        artifacts["metrics"] = Path(summary.metrics_path).name
    if summary.visual_provider is not None:
        artifacts["visual_updates"] = "visual_updates.csv"
    manifest = {
        "schema_version": 3,
        "experiment": "euroc_vio",
        **asdict(summary),
        "artifacts": artifacts,
    }
    (destination / "experiment_manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def load_runner_trajectory(
    path: str | Path,
    *,
    relative_time: bool = True,
) -> TimestampedTrajectory:
    """Load the runner's headered trajectory CSV for position evaluation."""
    trajectory_path = Path(path)
    with trajectory_path.open("r", encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    if len(rows) < 2:
        raise ValueError("runner trajectory must contain at least two samples")
    try:
        timestamps_ns = np.asarray([int(row["frame_timestamp_ns"]) for row in rows])
        positions = np.asarray(
            [[float(row["px"]), float(row["py"]), float(row["pz"])] for row in rows]
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError(f"invalid runner trajectory: {trajectory_path}") from exc
    timestamps = timestamps_ns.astype(float) * 1e-9
    if relative_time:
        timestamps = timestamps - timestamps[0]
    return TimestampedTrajectory(timestamps, positions)


def evaluate_run_artifacts(
    sequence_root: str | Path,
    output_dir: str | Path,
    *,
    max_gap: float = 0.02,
    rpe_delta: int = 1,
    with_scale: bool = False,
) -> dict[str, object]:
    """Evaluate a completed runner trajectory against EuRoC ground truth."""
    destination = Path(output_dir)
    # Use one absolute timestamp axis for artifact evaluation. Independently
    # zeroing estimate and ground truth would mis-associate estimators that
    # initialize after the beginning of the public sequence (for example
    # OpenVINS MH_01 with the upstream-recommended 40 s serial start).
    estimate = load_runner_trajectory(
        destination / "trajectory.csv",
        relative_time=False,
    )
    ground_truth = load_euroc_ground_truth(sequence_root, relative_time=False)
    timestamps, estimated_positions, gt_positions = associate_ground_truth(
        estimate, ground_truth, max_gap=max_gap
    )
    metrics: dict[str, object] = {
        "sequence": Path(sequence_root).name,
        "associated_samples": int(len(timestamps)),
        "duration_seconds": float(timestamps[-1] - timestamps[0]),
        "alignment": "sim3" if with_scale else "se3",
        "ate_rmse_m": ate(
            estimated_positions, gt_positions, align=True, with_scale=with_scale
        ),
        "rpe_translation_rmse_m": rpe(
            estimated_positions,
            gt_positions,
            delta=rpe_delta,
            align=True,
            with_scale=with_scale,
        ),
        "rpe_delta_samples": rpe_delta,
        "max_association_gap_seconds": max_gap,
    }
    (destination / "metrics.json").write_text(
        json.dumps(metrics, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return metrics


def run_synchronized_frames(
    packets: Iterable[SynchronizedFrame],
    output_dir: str | Path,
    *,
    backend: EstimatorBackend | None = None,
    visual_provider: VisualMeasurementProvider | None = None,
    gravity_alignment_window: int = 0,
    estimate_stationary_gyro_bias: bool = False,
) -> EuRoCRunSummary:
    packets = list(packets)
    if not packets:
        raise ValueError("At least one synchronized frame is required")
    samples = [sample for packet in packets for sample in packet.imu_samples]
    if not samples:
        raise ValueError("The synchronized stream contains no IMU samples")

    estimator = backend or ESKFBackend()
    estimator.initialize(samples[0].timestamp_ns)
    relative_mode = isinstance(estimator, CorrelationAwareESKFBackend)
    if relative_mode and not getattr(visual_provider, 'relative_pose', False):
        raise ValueError('Correlation-aware backend requires a relative pose provider')
    if estimate_stationary_gyro_bias and not gravity_alignment_window:
        raise ValueError("Stationary gyro bias requires a gravity alignment window")
    initialization_timestamp_ns = samples[0].timestamp_ns
    if gravity_alignment_window:
        if gravity_alignment_window < 10:
            raise ValueError("gravity_alignment_window must be >=10 or disabled")
        if not isinstance(estimator, ESKFBackend):
            raise ValueError("Gravity alignment is supported only for the built-in ESKF")
        if len(samples) < gravity_alignment_window:
            raise ValueError("Not enough IMU samples for gravity alignment")
        initial = samples[:gravity_alignment_window]
        initialization_timestamp_ns = initial[-1].timestamp_ns
        estimator.initialize(initialization_timestamp_ns)
        if not any(packet.frame.timestamp_ns >= initialization_timestamp_ns for packet in packets):
            raise ValueError("No camera frames remain after gravity initialization")
        estimator.initialize_from_stationary_imu(
            np.asarray([sample.linear_acceleration_m_s2 for sample in initial]),
            np.asarray([sample.angular_velocity_rad_s for sample in initial]),
            estimate_gyro_bias=estimate_stationary_gyro_bias,
        )
    propagated = 0
    visual_count = 0
    trajectory_rows: list[list[object]] = []
    health_rows: list[list[object]] = []
    visual_rows: list[list[object]] = []

    latest_imu = samples[gravity_alignment_window - 1] if gravity_alignment_window else samples[0]
    for packet in packets:
        if packet.frame.timestamp_ns < initialization_timestamp_ns:
            continue
        for sample in packet.imu_samples:
            latest_imu = sample
            if sample.timestamp_ns <= estimator.snapshot().timestamp_ns:
                continue
            estimator.process_imu(
                sample.timestamp_ns,
                sample.linear_acceleration_m_s2,
                sample.angular_velocity_rad_s,
            )
            propagated += 1

        if visual_provider is not None:
            lag_ns = packet.frame.timestamp_ns - estimator.snapshot().timestamp_ns
            if lag_ns < 0 or latest_imu.timestamp_ns > packet.frame.timestamp_ns:
                raise ValueError('Camera frame precedes available IMU state')
            if lag_ns > 10_000_000 or packet.frame.timestamp_ns - latest_imu.timestamp_ns > 10_000_000:
                raise ValueError('Camera/IMU timestamp lag exceeds 10 ms')
            if lag_ns > 0:
                # Causal zero-order hold to the camera boundary, not a future IMU sample.
                estimator.process_imu(
                    packet.frame.timestamp_ns,
                    latest_imu.linear_acceleration_m_s2,
                    latest_imu.angular_velocity_rad_s,
                )
            measurement = visual_provider.measure(packet, estimator.snapshot())
            if measurement is not None:
                if isinstance(measurement, RelativePoseMeasurement):
                    if not isinstance(estimator, CorrelationAwareESKFBackend):
                        raise ValueError("Relative pose requires the correlation-aware backend")
                    estimator.process_relative_pose(
                        estimator.snapshot().timestamp_ns,
                        measurement.translation,
                        measurement.rotation,
                        measurement.measurement_covariance,
                    )
                else:
                    estimator.process_visual_update(
                        packet.frame.timestamp_ns,
                        measurement.residual,
                        measurement.measurement_matrix,
                        measurement.measurement_covariance,
                    )
                visual_count += 1
                visual_rows.append(
                    [
                        packet.frame.timestamp_ns,
                        measurement.status,
                        measurement.detected_features,
                        measurement.tracked_features,
                        measurement.correspondence_count,
                        measurement.inlier_count,
                        ""
                        if measurement.inlier_ratio is None
                        else measurement.inlier_ratio,
                        estimator.health().innovation_nis,
                    ]
                )
            state_updated = getattr(visual_provider, "on_state_updated", None)
            if callable(state_updated):
                state_updated(packet, estimator.snapshot())
            if isinstance(estimator, CorrelationAwareESKFBackend):
                estimator.clone_current_pose()

        trajectory_rows.append(_state_row(packet.frame.timestamp_ns, estimator.snapshot()))
        health_rows.append(_health_row(packet.frame.timestamp_ns, estimator.health()))

    destination = Path(output_dir)
    destination.mkdir(parents=True, exist_ok=True)
    trajectory_path = destination / "trajectory.csv"
    health_path = destination / "health.csv"

    with trajectory_path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(
            [
                "frame_timestamp_ns",
                "state_timestamp_ns",
                "px",
                "py",
                "pz",
                "vx",
                "vy",
                "vz",
                "qw",
                "qx",
                "qy",
                "qz",
                "bax",
                "bay",
                "baz",
                "bgx",
                "bgy",
                "bgz",
            ]
        )
        writer.writerows(trajectory_rows)

    with health_path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(
            [
                "frame_timestamp_ns",
                "state_timestamp_ns",
                "initialized",
                "tracking_status",
                "propagated_imu_samples",
                "covariance_trace",
                "covariance_condition_number",
                "innovation_nis",
                "covariance_min_eigenvalue",
                "covariance_symmetry_error",
                "terminal_tracking_loss_observable",
                "reset_event",
                "relocalization_event",
            ]
        )
        writer.writerows(health_rows)

    if visual_provider is not None:
        with (destination / "visual_updates.csv").open(
            "w", encoding="utf-8", newline=""
        ) as stream:
            writer = csv.writer(stream)
            writer.writerow(
                [
                    "frame_timestamp_ns",
                    "status",
                    "detected_features",
                    "tracked_features",
                    "correspondence_count",
                    "inlier_count",
                    "inlier_ratio",
                    "innovation_nis",
                ]
            )
            writer.writerows(visual_rows)

    summary = EuRoCRunSummary(
        backend=estimator.name,
        camera_frames=len(packets),
        imu_samples=propagated,
        trajectory_rows=len(trajectory_rows),
        output_dir=str(destination),
        visual_provider=None if visual_provider is None else visual_provider.name,
        visual_measurements=visual_count,
    )
    _write_manifest(summary, destination)
    return summary


def run_euroc_sequence(
    sequence_root: str | Path,
    output_dir: str | Path,
    *,
    camera: str = "cam0",
    backend: EstimatorBackend | None = None,
    visual_provider: VisualMeasurementProvider | None = None,
    evaluate: bool = True,
    max_gap: float = 0.02,
    rpe_delta: int = 1,
    with_scale: bool = False,
    gravity_alignment_window: int = 0,
    estimate_stationary_gyro_bias: bool = False,
) -> EuRoCRunSummary:
    frames = read_camera_frames(sequence_root, camera=camera)
    imu_samples = read_imu_samples(sequence_root)
    packets = synchronize_camera_and_imu(frames, imu_samples, include_pre_first_frame=True)
    summary = run_synchronized_frames(
        packets, output_dir, backend=backend, visual_provider=visual_provider,
        gravity_alignment_window=gravity_alignment_window,
        estimate_stationary_gyro_bias=estimate_stationary_gyro_bias,
    )
    if not evaluate:
        return summary

    evaluate_run_artifacts(
        sequence_root,
        output_dir,
        max_gap=max_gap,
        rpe_delta=rpe_delta,
        with_scale=with_scale,
    )
    evaluated = EuRoCRunSummary(
        backend=summary.backend,
        camera_frames=summary.camera_frames,
        imu_samples=summary.imu_samples,
        trajectory_rows=summary.trajectory_rows,
        output_dir=summary.output_dir,
        metrics_path=str(Path(output_dir) / "metrics.json"),
        visual_provider=summary.visual_provider,
        visual_measurements=summary.visual_measurements,
    )
    _write_manifest(evaluated, Path(output_dir))
    return evaluated
