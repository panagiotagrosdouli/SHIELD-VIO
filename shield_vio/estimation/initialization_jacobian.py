"""Numerical linearization in a right-local attitude error convention."""
import numpy as np
from scipy.spatial.transform import Rotation

from shield_vio.estimation.initialization_state import InitializationState


def terminal_error(reference: InitializationState, state: InitializationState) -> np.ndarray:
    """Return [dp, dv, dtheta, dba, dbg], with right-local dtheta."""
    def rotation(s):
        q = np.asarray(s.quaternion_wxyz, dtype=float)
        return Rotation.from_quat(q[[1, 2, 3, 0]])
    if state.timestamp_s != reference.timestamp_s:
        raise ValueError("Terminal timestamps differ")
    return np.concatenate((
        state.position_m - reference.position_m,
        state.velocity_mps - reference.velocity_mps,
        (rotation(reference).inv() * rotation(state)).as_rotvec(),
        state.accel_bias_mps2 - reference.accel_bias_mps2,
        state.gyro_bias_rps - reference.gyro_bias_rps,
    ))


def terminal_jacobian(state_function, parameters, steps) -> np.ndarray:
    """Central differences in caller-defined local input coordinates.

    The caller must parameterize constrained quantities on their tangent
    spaces and keep support and gauge fixed across perturbations.
    """
    x = np.asarray(parameters, dtype=float)
    h = np.asarray(steps, dtype=float)
    if (x.ndim != 1 or x.size == 0 or h.shape != x.shape
            or not np.all(np.isfinite(x)) or not np.all(np.isfinite(h))
            or np.any(h <= 0)):
        raise ValueError("Invalid finite difference coordinates")
    reference = state_function(x.copy())
    j = np.empty((15, x.size))
    for k, step in enumerate(h):
        plus, minus = x.copy(), x.copy()
        plus[k] += step
        minus[k] -= step
        if not minus[k] < x[k] < plus[k]:
            raise ValueError("Finite difference step below numerical resolution")
        j[:, k] = (
            terminal_error(reference, state_function(plus))
            - terminal_error(reference, state_function(minus))
        ) / (plus[k] - minus[k])
    if not np.all(np.isfinite(j)):
        raise ValueError("Nonfinite terminal Jacobian")
    return j
