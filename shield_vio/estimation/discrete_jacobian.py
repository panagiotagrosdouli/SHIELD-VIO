"""Exact first derivative of the existing discrete ESKF nominal propagation map."""

from __future__ import annotations

import numpy as np

from shield_vio.core.math import nearest_psd, quat_to_rot, skew, small_angle_quat
from shield_vio.estimation.eskf import ErrorStateEKF
from shield_vio.estimation.state import VIOState


def right_jacobian(phi: np.ndarray) -> np.ndarray:
    phi = np.asarray(phi, dtype=float).reshape(3)
    a = np.linalg.norm(phi)
    k = skew(phi)
    if a < 1e-4:
        a2 = a * a
        c1 = 0.5 - a2 / 24 + a2 * a2 / 720
        c2 = 1 / 6 - a2 / 120 + a2 * a2 / 5040
    else:
        c1 = (1 - np.cos(a)) / a**2
        c2 = (a - np.sin(a)) / a**3
    return np.eye(3) - c1 * k + c2 * (k @ k)


def discrete_transition(state: VIOState, accel_m, gyro_m, dt: float) -> np.ndarray:
    """Right-multiplicative attitude error; p,v in world, biases in IMU frame."""
    accel = np.asarray(accel_m, dtype=float).reshape(3) - state.accel_bias
    gyro = np.asarray(gyro_m, dtype=float).reshape(3) - state.gyro_bias
    if not np.isfinite(dt) or dt <= 0 or not np.isfinite(np.r_[accel, gyro]).all():
        raise ValueError("finite IMU and positive finite dt required")
    r = quat_to_rot(state.orientation)
    phi = gyro * dt
    d = quat_to_rot(small_angle_quat(phi))
    a = -(r @ skew(accel))
    f = np.eye(15)
    f[:3, 3:6] = np.eye(3) * dt
    f[:3, 6:9] = a * (0.5 * dt**2)
    f[:3, 9:12] = -r * (0.5 * dt**2)
    f[3:6, 6:9] = a * dt
    f[3:6, 9:12] = -r * dt
    f[6:9, 6:9] = d.T
    f[6:9, 12:15] = -right_jacobian(phi) * dt
    return f


class DiscreteJacobianESKF(ErrorStateEKF):
    """Opt-in candidate; nominal state and legacy Qd are intentionally unchanged."""

    def propagate_with_transition(self, state, accel_m, gyro_m, dt):
        f = discrete_transition(state, accel_m, gyro_m, dt)
        propagated, _, qd = super().propagate_with_transition(state, accel_m, gyro_m, dt)
        propagated.covariance = nearest_psd(f @ state.covariance @ f.T + qd)
        return propagated, f, qd
