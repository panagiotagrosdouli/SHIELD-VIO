"""Regression tests for gravity-aligned terminal state construction."""
import numpy as np
import pytest
from scipy.spatial.transform import Rotation

from shield_vio.estimation.initialization_state import terminal_state


def test_terminal_state_rotated_frame() -> None:
    frame = Rotation.from_euler("x", 60, degrees=True)
    t = np.array([0.0, 0.1, 0.2])
    v = np.array([1.0, 0.0, 0.0])
    ba = np.array([0.1, -0.2, 0.3])
    bg = np.array([0.01, 0.02, -0.03])
    g = frame.apply([0.0, 0.0, -9.81])
    p = frame.apply(t[:, None] * v)
    r = np.repeat(frame.as_matrix()[None], 3, axis=0)
    a = np.repeat((np.array([0.0, 0.0, 9.81]) + ba)[None], 2, axis=0)
    state = terminal_state(t, p, r, a, frame.apply(v), g, ba, bg)
    np.testing.assert_allclose(state.position_m, [0.2, 0, 0], atol=1e-10)
    np.testing.assert_allclose(state.velocity_mps, v, atol=1e-10)
    np.testing.assert_allclose(state.quaternion_wxyz, [1, 0, 0, 0], atol=1e-10)
    np.testing.assert_allclose(state.accel_bias_mps2, ba)
    np.testing.assert_allclose(state.gyro_bias_rps, bg)
    assert state.timestamp_s == t[-1]


def test_terminal_state_rejects_nonincreasing_time() -> None:
    with pytest.raises(ValueError, match="increase"):
        terminal_state(
            np.array([0.1, 0.1]), np.zeros((2, 3)),
            np.repeat(np.eye(3)[None], 2, axis=0), np.zeros((1, 3)),
            np.zeros(3), np.array([0, 0, -9.81]), np.zeros(3), np.zeros(3),
        )
