from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ros2_ws/src/shield_vio_estimator"))

from shield_vio.features.health_vector import FEATURE_NAMES
from shield_vio.ros2.runtime import (
    CausalHealthFeatureBuilder,
    DegradationConfig,
    NavigationSupervisorPolicy,
    SensorDegrader,
    ShieldLevel,
    SupervisorConfig,
)
from shield_vio_estimator.core import StereoEstimatorCore


def _health(timestamp_ns: int, *, nis: float | None = None, tracked: int = 20) -> dict:
    return {
        "timestamp_ns": timestamp_ns,
        "covariance_trace": 0.5 + timestamp_ns * 1e-12,
        "covariance_condition_number": 4.0,
        "innovation_nis": nis,
        "tracking_status": "tracking",
        "visual_update_available": True,
        "detected_features": 40,
        "tracked_features": tracked,
        "correspondence_count": 30,
        "inlier_count": tracked,
        "inlier_ratio": 0.9,
    }


def test_live_feature_builder_matches_canonical_causal_schema() -> None:
    builder = CausalHealthFeatureBuilder(history_seconds=0.5)
    assert builder.append(_health(1_000_000_000, nis=None)) is None
    result = builder.append(_health(1_100_000_000, nis=4.0, tracked=15))

    assert result is not None
    timestamp, features = result
    assert timestamp == 1_100_000_000
    assert builder.feature_names == FEATURE_NAMES
    assert features.shape == (len(FEATURE_NAMES),)
    assert np.all(np.isfinite(features))
    assert features[FEATURE_NAMES.index("innovation_nis_missing")] == 0.0
    assert features[FEATURE_NAMES.index("tracked_features")] == 15.0


def test_supervisor_escalates_immediately_and_requires_clear_hysteresis() -> None:
    policy = NavigationSupervisorPolicy(SupervisorConfig(clear_samples=3))
    slow = policy.update([0.3], horizons_s=[1.0])
    assert slow.level is ShieldLevel.SLOW
    assert slow.speed_fraction == pytest.approx(0.45)

    halt = policy.update([0.85], horizons_s=[1.0])
    assert halt.level is ShieldLevel.HALT
    assert halt.cancel_navigation
    assert not halt.emergency_stop

    for _ in range(2):
        still_halted = policy.update([0.05], horizons_s=[1.0])
        assert still_halted.level is ShieldLevel.HALT
    clear = policy.update([0.05], horizons_s=[1.0])
    assert clear.level is ShieldLevel.NORMAL


def test_supervisor_uses_conservative_stale_fallback() -> None:
    policy = NavigationSupervisorPolicy(
        SupervisorConfig(stale_hold_s=0.2, stale_halt_s=0.8)
    )
    assert policy.update([0.01], horizons_s=[1.0], age_s=0.3).level is ShieldLevel.HOLD
    halt = policy.update([0.01], horizons_s=[1.0], age_s=0.9)
    assert halt.level is ShieldLevel.HALT
    assert halt.cancel_navigation


def test_supervisor_rejects_bad_risk_and_horizon_values() -> None:
    policy = NavigationSupervisorPolicy()
    with pytest.raises(ValueError, match="paired vectors"):
        policy.update([0.2, 0.3], horizons_s=[1.0])
    with pytest.raises(ValueError, match="valid paired vectors"):
        policy.update([1.2], horizons_s=[1.0])


def test_sensor_degrader_applies_deterministic_image_and_imu_perturbations() -> None:
    config = DegradationConfig(
        camera_brightness_scale=0.5,
        camera_contrast_scale=0.2,
        camera_motion_blur_px=3,
        camera_texture_scale=0.1,
        camera_noise_std_px=2.0,
        accel_bias_mps2=(0.1, 0.0, 0.0),
        gyro_bias_rps=(0.0, 0.02, 0.0),
        timestamp_offset_ns=500_000,
    )
    image = np.full((32, 32), 200, dtype=np.uint8)
    first = SensorDegrader(config, seed=7)
    second = SensorDegrader(config, seed=7)
    np.testing.assert_array_equal(first.image(image), second.image(image))
    timestamp, acceleration, gyro = first.imu(
        1_000_000_000, np.array([0.0, 0.0, 9.81]), np.zeros(3)
    )
    assert timestamp == 1_000_500_000
    np.testing.assert_allclose(acceleration, [0.1, 0.0, 9.81])
    np.testing.assert_allclose(gyro, [0.0, 0.02, 0.0])


def test_sensor_dropout_and_invalid_degradation_config() -> None:
    degrader = SensorDegrader(
        DegradationConfig(camera_dropout_probability=1.0, imu_dropout_probability=1.0),
        seed=3,
    )
    assert degrader.image(np.zeros((8, 8), dtype=np.uint8)) is None
    assert degrader.imu(100, np.zeros(3), np.zeros(3)) is None
    with pytest.raises(ValueError, match="dropout probabilities"):
        DegradationConfig(camera_dropout_probability=1.1)
    with pytest.raises(ValueError, match="must be finite"):
        DegradationConfig(camera_brightness_scale=float("nan"))


def test_stereo_core_initializes_from_stationary_gravity_and_gyro_bias() -> None:
    camera = np.array([[200.0, 0.0, 16.0], [0.0, 200.0, 16.0], [0.0, 0.0, 1.0]])
    core = StereoEstimatorCore(
        left_camera_matrix=camera,
        right_camera_matrix=camera,
        rotation_right_left=np.eye(3),
        translation_right_left_m=np.array([0.1, 0.0, 0.0]),
        transform_base_camera=np.eye(4),
    )
    for index in range(40):
        core.add_imu(index * 5_000_000, np.array([0.0, 0.0, 9.80665]), np.array([0.0, 0.0, 0.01]))
    result = core.process_stereo(
        195_000_000,
        np.zeros((32, 32), dtype=np.uint8),
        np.zeros((32, 32), dtype=np.uint8),
    )

    assert result.state is not None
    np.testing.assert_allclose(result.state.orientation_wxyz, [1.0, 0.0, 0.0, 0.0], atol=1e-8)
    np.testing.assert_allclose(result.state.gyro_bias, [0.0, 0.0, 0.01], atol=1e-10)
    np.testing.assert_allclose(result.state.accel_bias, np.zeros(3), atol=1e-8)
    prior_bias_covariance = result.state.covariance[9:15, 9:15].copy()
    core.reset(reset_biases=False)
    reset_state = core.backend.snapshot()
    np.testing.assert_allclose(reset_state.gyro_bias, result.state.gyro_bias)
    np.testing.assert_allclose(reset_state.covariance[9:15, 9:15], prior_bias_covariance)
