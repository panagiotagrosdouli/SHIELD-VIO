from __future__ import annotations

import numpy as np

from shield_vio.core.math import quat_to_rot, small_angle_quat
from shield_vio.estimation.state import VIOState
from shield_vio.estimation.stochastic_cloning import (
    clone_nominal_state,
    inject_joint_correction,
    update_relative_pose,
    clone_pose_covariance,
    cloned_linear_update,
    propagate_cloned_covariance,
    relative_position_model,
    relative_pose_residual,
    reset_cloned_covariance,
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


def test_relative_pose_jacobian_at_nonzero_rotation_residual() -> None:
    p = np.array([1.2, -0.4, 0.7])
    pc = np.array([0.2, 0.1, -0.5])
    rotation = quat_to_rot(small_angle_quat(np.array([0.3, -0.2, 0.1])))
    clone = quat_to_rot(small_angle_quat(np.array([-0.2, 0.4, 0.1])))
    measured = quat_to_rot(small_angle_quat(np.array([0.1, 0.2, -0.3])))
    translation = np.array([0.8, 0.2, 0.5])
    _, h = relative_pose_residual(p, rotation, pc, clone, translation, measured)
    eps = 1e-5
    for column in (0, 1, 2, 6, 7, 8, 15, 16, 17, 18, 19, 20):
        def residual(sign: float) -> np.ndarray:
            dx = np.eye(21)[column] * eps * sign
            result, _ = relative_pose_residual(
                p + dx[:3],
                rotation @ quat_to_rot(small_angle_quat(dx[6:9])),
                pc + dx[15:18],
                clone @ quat_to_rot(small_angle_quat(dx[18:21])),
                translation,
                measured,
            )
            return result

        numerical = (residual(-1.0) - residual(1.0)) / (2 * eps)
        np.testing.assert_allclose(numerical, h[:, column], atol=1e-7)


def test_joint_reset_preserves_psd_and_transports_cross_blocks() -> None:
    p = clone_pose_covariance(np.eye(15))
    dx = np.zeros(21)
    np.testing.assert_allclose(reset_cloned_covariance(p, dx), p)
    dx[6:9] = [0.2, -0.1, 0.3]
    dx[18:21] = [-0.1, 0.2, 0.1]
    result = reset_cloned_covariance(p, dx)
    np.testing.assert_allclose(result, result.T, atol=1e-12)
    assert np.linalg.eigvalsh(result).min() >= -1e-12
    assert not np.allclose(result[6:9, 18:21], p[6:9, 18:21])


def test_joint_injection_updates_both_nominal_poses_without_mutating_inputs() -> None:
    state = VIOState()
    clone, p = clone_nominal_state(state)
    dx = np.linspace(0.01, 0.21, 21)
    result, corrected, posterior = inject_joint_correction(state, clone, p, dx)
    np.testing.assert_allclose(result.position, dx[:3])
    np.testing.assert_allclose(result.velocity, dx[3:6])
    np.testing.assert_allclose(result.orientation, small_angle_quat(dx[6:9]))
    np.testing.assert_allclose(result.accel_bias, dx[9:12])
    np.testing.assert_allclose(result.gyro_bias, dx[12:15])
    np.testing.assert_allclose(corrected.position, dx[15:18])
    np.testing.assert_allclose(corrected.orientation, small_angle_quat(dx[18:21]))
    np.testing.assert_allclose(result.covariance, posterior[:15, :15])
    np.testing.assert_allclose(state.position, np.zeros(3))
    np.testing.assert_allclose(clone.position, np.zeros(3))


def test_relative_update_reduces_translation_residual_after_propagation() -> None:
    state = VIOState()
    clone, p = clone_nominal_state(state)
    state.position = np.array([1.0, 0.0, 0.0])
    q = np.zeros((15, 15))
    q[:3, :3] = 0.1 * np.eye(3)
    p = propagate_cloned_covariance(p, np.eye(15), q)
    state.covariance = p[:15, :15].copy()
    result, corrected, posterior, nis = update_relative_pose(
        state, clone, p, np.array([0.5, 0.0, 0.0]), np.eye(3), 0.01 * np.eye(6)
    )
    assert abs(result.position[0] - corrected.position[0] - 0.5) < 0.05
    assert nis > 0
    assert np.linalg.eigvalsh(posterior).min() >= -1e-12
