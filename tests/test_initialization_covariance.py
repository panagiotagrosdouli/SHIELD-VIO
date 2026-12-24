import numpy as np
import pytest

from shield_vio.estimation.initialization_covariance import transport_initial_covariance


def test_transport_preserves_joint_correlations():
    c = np.array([[2.0, 0.6], [0.6, 1.0]])
    j = np.zeros((15, 2))
    j[0, 0] = 2.0
    j[3, 1] = -3.0
    q = np.eye(15) * 0.1
    p = transport_initial_covariance(c, j, q)
    np.testing.assert_allclose(p, j @ c @ j.T + q)
    assert p[0, 3] == pytest.approx(-3.6)
    assert np.min(np.linalg.eigvalsh(p)) > 0


@pytest.mark.parametrize("c", [
    np.array([[1.0, 0.5], [0.0, 1.0]]),
    np.diag([1.0, -1.0]),
    np.diag([1.0, np.nan]),
])
def test_transport_rejects_invalid_joint_covariance(c):
    with pytest.raises(ValueError):
        transport_initial_covariance(c, np.zeros((15, 2)), np.eye(15))


def test_transport_rejects_singular_terminal_prior():
    with pytest.raises(ValueError, match="positive definite"):
        transport_initial_covariance(
            np.eye(2), np.zeros((15, 2)), np.zeros((15, 15)),
        )


def test_transport_rejects_invalid_jacobian_shape():
    with pytest.raises(ValueError, match="dimensions"):
        transport_initial_covariance(np.eye(2), np.zeros((14, 2)), np.eye(15))


def test_transport_rejects_indefinite_additive_covariance():
    q = np.eye(15)
    q[0, 0] = -1
    with pytest.raises(ValueError, match="semidefinite"):
        transport_initial_covariance(np.eye(2), np.zeros((15, 2)), q)
