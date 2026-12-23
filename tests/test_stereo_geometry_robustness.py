import numpy as np
import pytest

from shield_vio.vision.stereo_geometry import triangulate_stereo_points


def test_low_parallax_rejected():
    k = np.diag([400., 400., 1.])
    result = triangulate_stereo_points(
        np.array([[0., 0.], [0., 0.]]),
        np.array([[-40., 0.], [-0.5, 0.]]),
        k, k, np.eye(3), np.array([-0.1, 0., 0.]),
        min_parallax_deg=0.1,
    )
    np.testing.assert_array_equal(result.valid_mask, [True, False])
    np.testing.assert_allclose(result.points_left_m[0], [0., 0., 1.], atol=1e-8)


def test_point_at_infinity_does_not_invalidate_other_points():
    k = np.diag([400., 400., 1.])
    result = triangulate_stereo_points(
        np.zeros((2, 2)), np.array([[-40., 0.], [0., 0.]]),
        k, k, np.eye(3), np.array([-0.1, 0., 0.]),
    )
    np.testing.assert_array_equal(result.valid_mask, [True, False])
    assert np.isfinite(result.reprojection_error_left_px).all()


def test_zero_baseline_rejected():
    with pytest.raises(ValueError, match="baseline"):
        triangulate_stereo_points(np.zeros((1, 2)), np.zeros((1, 2)),
                                  np.eye(3), np.eye(3), np.eye(3), np.zeros(3))
