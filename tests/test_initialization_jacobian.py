import numpy as np
import pytest
from scipy.spatial.transform import Rotation

from shield_vio.estimation.initialization_state import InitializationState
from shield_vio.estimation.initialization_jacobian import terminal_error, terminal_jacobian


def make_state(x):
    base = Rotation.from_euler("xyz", [0.4, -0.3, 0.8])
    q = (base * Rotation.from_rotvec(x[6:9])).as_quat()
    return InitializationState(
        x[:3].copy(), x[3:6].copy(), q[[3, 0, 1, 2]],
        x[9:12].copy(), x[12:15].copy(), 2.0,
    )


def test_right_local_jacobian_identity():
    x = np.zeros(15)
    j = terminal_jacobian(make_state, x, np.full(15, 1e-5))
    np.testing.assert_allclose(j, np.eye(15), atol=1e-9)


def test_quaternion_sign_invariance():
    a = make_state(np.zeros(15))
    b = InitializationState(
        a.position_m, a.velocity_mps, -a.quaternion_wxyz,
        a.accel_bias_mps2, a.gyro_bias_rps, a.timestamp_s,
    )
    np.testing.assert_allclose(terminal_error(a, b), np.zeros(15), atol=1e-12)


@pytest.mark.parametrize("step", [0.0, -1.0, np.nan])
def test_invalid_difference_step(step):
    with pytest.raises(ValueError):
        terminal_jacobian(make_state, np.zeros(15), np.full(15, step))
