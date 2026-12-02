import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parents[1]))

from shield_vio_estimator.core import StereoEstimatorCore


def test_stationary_imu_initializes_core_with_finite_covariance() -> None:
    camera = np.array([[200.0, 0.0, 16.0], [0.0, 200.0, 16.0], [0.0, 0.0, 1.0]])
    core = StereoEstimatorCore(
        left_camera_matrix=camera,
        right_camera_matrix=camera,
        rotation_right_left=np.eye(3),
        translation_right_left_m=np.array([0.1, 0.0, 0.0]),
        transform_base_camera=np.eye(4),
    )
    for index in range(40):
        core.add_imu(index * 5_000_000, np.array([0.0, 0.0, 9.80665]), np.zeros(3))
    result = core.process_stereo(195_000_000, np.zeros((32, 32), dtype=np.uint8), np.zeros((32, 32), dtype=np.uint8))
    assert result.state is not None
    assert result.health is not None
    assert np.all(np.isfinite(result.state.covariance))
    assert abs(np.linalg.norm(result.state.orientation_wxyz) - 1.0) < 1e-10


def test_core_rejects_non_monotonic_imu_samples() -> None:
    camera = np.eye(3)
    core = StereoEstimatorCore(
        left_camera_matrix=camera, right_camera_matrix=camera,
        rotation_right_left=np.eye(3), translation_right_left_m=np.array([0.1, 0.0, 0.0]),
        transform_base_camera=np.eye(4),
    )
    core.add_imu(10, np.zeros(3), np.zeros(3))
    try:
        core.add_imu(10, np.zeros(3), np.zeros(3))
    except ValueError as exc:
        assert "strictly increasing" in str(exc)
    else:
        raise AssertionError("duplicate IMU timestamps must be rejected")
