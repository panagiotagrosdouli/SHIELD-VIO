"""Construct a terminal nominal state; covariance and acceptance are separate."""
from dataclasses import dataclass

import numpy as np
from scipy.spatial.transform import Rotation


@dataclass(frozen=True)
class InitializationState:
    position_m: np.ndarray
    velocity_mps: np.ndarray
    quaternion_wxyz: np.ndarray
    accel_bias_mps2: np.ndarray
    gyro_bias_rps: np.ndarray
    timestamp_s: float


def terminal_state(
    times_s: np.ndarray,
    positions_m: np.ndarray,
    rotations: np.ndarray,
    accelerations_mps2: np.ndarray,
    initial_velocity_mps: np.ndarray,
    gravity_mps2: np.ndarray,
    accel_bias_mps2: np.ndarray,
    gyro_bias_rps: np.ndarray,
) -> InitializationState:
    """Transport a fitted state to the last observed timestamp.

    All poses are metric IMU-origin poses in one anchored world frame.
    Rotations map body to that frame, including the final pose.
    The caller must enforce both fit acceptance gates and causal support.
    """
    t, p, r, a, v, g, ba, bg = map(
        lambda x: np.asarray(x, dtype=float),
        (times_s, positions_m, rotations, accelerations_mps2,
         initial_velocity_mps, gravity_mps2, accel_bias_mps2, gyro_bias_rps),
    )
    if t.ndim != 1 or t.size < 2:
        raise ValueError("Invalid timestamps")
    n = t.size
    if (p.shape != (n, 3) or r.shape != (n, 3, 3) or a.shape != (n - 1, 3)
            or any(x.shape != (3,) for x in (v, g, ba, bg))):
        raise ValueError("Invalid state input shapes")
    if not all(np.all(np.isfinite(x)) for x in (t, p, r, a, v, g, ba, bg)):
        raise ValueError("Nonfinite state input")
    dt = np.diff(t)
    if np.any(dt <= 0):
        raise ValueError("Timestamps must increase")
    if (not np.allclose(r.transpose(0, 2, 1) @ r, np.eye(3), atol=1e-6)
            or not np.allclose(np.linalg.det(r), 1.0, atol=1e-6)):
        raise ValueError("Invalid body rotations")
    if not np.isclose(np.linalg.norm(g), 9.81, rtol=0, atol=1e-4):
        raise ValueError("Invalid gravity magnitude")
    alignment, _ = Rotation.align_vectors(
        np.array([[0.0, 0.0, -1.0]]), (g / np.linalg.norm(g))[None, :],
    )
    velocity = v.copy()
    for k, step in enumerate(dt):
        velocity += (r[k] @ (a[k] - ba) + g) * step
    q = (alignment * Rotation.from_matrix(r[-1])).as_quat()
    q = q[[3, 0, 1, 2]]
    if q[0] < 0:
        q = -q
    return InitializationState(
        alignment.apply(p[-1] - p[0]), alignment.apply(velocity),
        q, ba.copy(), bg.copy(), float(t[-1]),
    )
