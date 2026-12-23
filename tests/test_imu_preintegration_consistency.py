"""Numerical checks of the discrete preintegration model."""
import numpy as np
import pytest

from shield_vio.preintegration.imu_preintegrator import IMUPreintegrator
from shield_vio.estimation.error_state_ekf import so3_log


def integrate(ba, bg):
    p = IMUPreintegrator(0.08, 0.004)
    for k in range(20):
        p.integrate(np.array([0.5 + 0.02*k, -0.3, 9.5]),
                    np.array([0.3, -0.4 + 0.01*k, 0.2]),
                    0.01, ba, bg)
    return p.result()


def difference(reference, value):
    return np.r_[value.delta_position_m-reference.delta_position_m,
                 value.delta_velocity_mps-reference.delta_velocity_mps,
                 so3_log(reference.delta_rotation.T @ value.delta_rotation)]


@pytest.mark.parametrize("bias", ["accel", "gyro"])
def test_bias_jacobians_against_finite_difference(bias):
    ba = np.array([0.02, -0.01, 0.03])
    bg = np.array([0.01, 0.02, -0.01])
    reference = integrate(ba, bg)
    eps = 1e-6
    columns = []
    for axis in np.eye(3):
        da = eps * axis if bias == "accel" else np.zeros(3)
        dg = eps * axis if bias == "gyro" else np.zeros(3)
        columns.append((difference(reference, integrate(ba+da, bg+dg))
                        - difference(reference, integrate(ba-da, bg-dg))) / (2*eps))
    expected = getattr(reference, "jacobian_bias_" + bias)
    np.testing.assert_allclose(expected, np.column_stack(columns), atol=1e-8, rtol=1e-5)


@pytest.mark.parametrize("rate", [50, 100, 200, 400])
def test_noise_density_scaling(rate):
    p = IMUPreintegrator(0.08, 0.004)
    for _ in range(rate):
        p.integrate(np.zeros(3), np.zeros(3), 1.0/rate)
    cov = p.result().covariance
    np.testing.assert_allclose(cov[3:6, 3:6], np.eye(3)*0.08**2, atol=1e-12)
    np.testing.assert_allclose(cov[6:9, 6:9], np.eye(3)*0.004**2, atol=1e-12)
    np.testing.assert_allclose(cov[:3, 3:6], np.eye(3)*0.08**2/2, atol=1e-12)
    np.testing.assert_allclose(cov[:3, :3], np.eye(3)*0.08**2*(1/3-1/(12*rate**2)), atol=1e-12)
    assert np.linalg.eigvalsh(cov).min() >= -1e-12
