import numpy as np
import pytest

from scripts.prepare_gazebo_openvins_replay import OPTICAL_TO_IMU
from scripts.evaluate_gazebo_openvins_replay import rotation


def test_optical_basis_and_proper_rotation():
    np.testing.assert_array_equal(OPTICAL_TO_IMU @ [0, 0, 1], [1, 0, 0])
    np.testing.assert_array_equal(OPTICAL_TO_IMU @ [1, 0, 0], [0, -1, 0])
    np.testing.assert_array_equal(OPTICAL_TO_IMU @ [0, 1, 0], [0, 0, -1])
    np.testing.assert_array_equal(OPTICAL_TO_IMU.T @ OPTICAL_TO_IMU, np.eye(3))
    assert np.linalg.det(OPTICAL_TO_IMU) == pytest.approx(1)


def test_reference_rotation():
    np.testing.assert_allclose(rotation([1, 0, 0, 0]), np.eye(3))
    np.testing.assert_allclose(rotation([2**-.5, 0, 0, 2**-.5]) @ [1, 0, 0], [0, 1, 0], atol=1e-12)
