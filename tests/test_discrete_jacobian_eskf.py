import numpy as np
import pytest

from shield_vio.core.math import quat_multiply, quat_to_rot, small_angle_quat
from shield_vio.estimation.discrete_jacobian import DiscreteJacobianESKF, discrete_transition
from shield_vio.estimation.eskf import ErrorStateEKF
from shield_vio.estimation.state import VIOState


def perturb(state, delta):
    s = state.copy()
    s.position += delta[:3]
    s.velocity += delta[3:6]
    s.orientation = quat_multiply(s.orientation, small_angle_quat(delta[6:9]))
    s.accel_bias += delta[9:12]
    s.gyro_bias += delta[12:15]
    return s


def difference(ref, s):
    r = quat_to_rot(ref.orientation).T @ quat_to_rot(s.orientation)
    theta = 0.5 * np.array([r[2, 1] - r[1, 2], r[0, 2] - r[2, 0],
                            r[1, 0] - r[0, 1]])
    return np.r_[s.position-ref.position, s.velocity-ref.velocity, theta,
                 s.accel_bias-ref.accel_bias, s.gyro_bias-ref.gyro_bias]


@pytest.mark.parametrize("dt, rate", [(0.005, [0., 0., 0.]), (0.01, [.3, -.7, .2]),
                                       (0.1, [1.4, -2., .9])])
def test_all_15_columns_against_discrete_nominal_map(dt, rate):
    s = VIOState(position=np.array([.3, -.7, 1.]), velocity=np.array([1., 2., -.5]),
                 orientation=small_angle_quat(np.array([.2, -.4, .3])),
                 accel_bias=np.array([.02, .03, -.01]), gyro_bias=np.array([.04, -.01, .02]))
    accel = np.array([.7, -1.3, 9.5])
    gyro = np.asarray(rate) + s.gyro_bias
    legacy = ErrorStateEKF()
    reference = legacy.propagate(s, accel, gyro, dt)
    eps = 1e-6
    numerical = np.column_stack([
        (difference(reference, legacy.propagate(perturb(s, eps * e), accel, gyro, dt))
         - difference(reference, legacy.propagate(perturb(s, -eps * e), accel, gyro, dt)))
        / (2 * eps) for e in np.eye(15)
    ])
    f = discrete_transition(s, accel, gyro, dt)
    np.testing.assert_allclose(f, numerical, rtol=2e-6, atol=2e-8)
    candidate, actual, noise = DiscreteJacobianESKF().propagate_with_transition(s, accel, gyro, dt)
    np.testing.assert_allclose(actual, f)
    np.testing.assert_allclose(difference(reference, candidate), 0, atol=1e-12)
    np.testing.assert_allclose(candidate.covariance, f @ s.covariance @ f.T + noise, atol=1e-9)
    assert np.min(np.linalg.eigvalsh(candidate.covariance)) >= 0


def test_reject_invalid_dt():
    with pytest.raises(ValueError):
        discrete_transition(VIOState(), np.zeros(3), np.zeros(3), np.nan)
