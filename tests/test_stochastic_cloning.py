from __future__ import annotations

import numpy as np

from shield_vio.core.math import quat_to_rot, small_angle_quat
from shield_vio.estimation.stochastic_cloning import (
    clone_pose_covariance,
    cloned_linear_update,
    propagate_cloned_covariance,
    relative_position_model,
)


def test_exact_clone_cancels_common_translation_uncertainty() -> None:
    p = clone_pose_covariance(np.eye(15))
    _, h = relative_position_model(np.zeros(3), np.zeros(3), np.eye(3))
    np.testing.assert_allclose(h @ p @ h.T, 0.0, atol=1e-12)
    dx, posterior, nis = cloned_linear_update(p, np.ones(3), h, np.eye(3))
    np.testing.assert_allclose(dx, 0.0, atol=1e-12)
    np.testing.assert_allclose(posterior, p, atol=1e-12)
    np.testing.assert_allclose(nis, 3.0)


def test_propagation_preserves_clone_and_cross_covariance() -> None:
    p = clone_pose_covariance(np.eye(15))
    f = np.eye(15)
    f[:3, 3:6] = 0.2 * np.eye(3)
    q = 0.1 * np.eye(15)
    result = propagate_cloned_covariance(p, f, q)
    np.testing.assert_allclose(result[15:, 15:], p[15:, 15:])
    np.testing.assert_allclose(result[:15, 15:], f @ p[:15, 15:])
    np.testing.assert_allclose(result[:15, :15], f @ p[:15, :15] @ f.T + q)
    assert np.min(np.linalg.eigvalsh(result)) >= -1e-12


def test_relative_position_clone_attitude_jacobian() -> None:
    position = np.array([2.0, -1.0, 0.5])
    clone = np.array([0.1, 0.3, -0.4])
    rotation = quat_to_rot(small_angle_quat(np.array([0.2, -0.3, 0.4])))
    _, h = relative_position_model(position, clone, rotation)
    eps = 1e-6
    for i in range(3):
        delta = np.eye(3)[i] * eps
        plus, _ = relative_position_model(
            position, clone, rotation @ quat_to_rot(small_angle_quat(delta))
        )
        minus, _ = relative_position_model(
            position, clone, rotation @ quat_to_rot(small_angle_quat(-delta))
        )
        np.testing.assert_allclose((plus - minus) / (2 * eps), h[:, 18 + i], atol=1e-8)
