from __future__ import annotations

import numpy as np
import cv2

from shield_vio.core.math import quat_to_rot, small_angle_quat, so3_right_jacobian
from shield_vio.estimation.eskf import ErrorStateEKF
from shield_vio.estimation.state import VIOState


def test_so3_right_jacobian_matches_finite_difference_of_recentered_error() -> None:
    correction = np.array([0.31, -0.22, 0.17])
    # OpenCV's Rodrigues matrix logarithm rounds rotations below roughly 1e-5
    # radians to zero; use a larger symmetric perturbation and a looser truncation bound.
    epsilon = 1e-4
    jacobian = np.empty((3, 3))
    for axis in range(3):
        delta = np.eye(3)[axis] * epsilon
        plus = quat_to_rot(small_angle_quat(-correction)) @ quat_to_rot(
            small_angle_quat(correction + delta)
        )
        minus = quat_to_rot(small_angle_quat(-correction)) @ quat_to_rot(
            small_angle_quat(correction - delta)
        )
        log_plus = np.asarray(cv2.Rodrigues(plus)[0]).reshape(3)
        log_minus = np.asarray(cv2.Rodrigues(minus)[0]).reshape(3)
        jacobian[:, axis] = (log_plus - log_minus) / (2.0 * epsilon)

    np.testing.assert_allclose(jacobian, so3_right_jacobian(correction), atol=2e-8)


def test_orientation_update_transports_full_covariance_to_new_tangent() -> None:
    rng = np.random.default_rng(42)
    factor = rng.normal(size=(15, 15))
    prior = factor @ factor.T + np.eye(15) * 0.5
    state = VIOState(covariance=prior.copy())
    estimator = ErrorStateEKF()
    observation = np.zeros((3, 15))
    observation[:, 6:9] = np.eye(3)
    measurement_noise = np.diag([0.02, 0.03, 0.04])
    residual = np.array([0.25, -0.18, 0.12])

    innovation_covariance = observation @ prior @ observation.T + measurement_noise
    gain = np.linalg.solve(innovation_covariance, observation @ prior).T
    correction = gain @ residual
    joseph = np.eye(15) - gain @ observation
    posterior_before_reset = joseph @ prior @ joseph.T + gain @ measurement_noise @ gain.T
    reset = np.eye(15)
    reset[6:9, 6:9] = so3_right_jacobian(correction[6:9])

    result = estimator.update_linear(state, residual, observation, measurement_noise)

    np.testing.assert_allclose(
        result.covariance,
        reset @ posterior_before_reset @ reset.T,
        atol=2e-8,
    )
    assert np.linalg.eigvalsh(result.covariance).min() > 0.0
    assert np.linalg.norm(result.covariance[6:9, :6] - posterior_before_reset[6:9, :6]) > 1e-7
