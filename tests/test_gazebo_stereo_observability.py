import numpy as np

from scripts.audit_gazebo_stereo_observability import geometry_mask, ratio_matches


def test_rectified_geometry_rejects_bad_sign_vertical_and_depth():
    left = np.array([[10, 5], [10, 5], [10, 5], [10, 5], [10, 5]])
    right = np.array([[4, 5], [16, 5], [4, 8], [9.9, 5], [-500, 5]])
    valid, vertical, depth = geometry_mask(left, right, 200., .12)
    assert valid.tolist() == [True, False, False, False, False]
    assert vertical[2] == 3
    assert depth[0] == 4
    assert np.isinf(depth[1])


def test_missing_descriptors_and_empty_geometry():
    assert ratio_matches(None, None) == []
    a = np.empty((0, 2))
    assert geometry_mask(a, a, 200., .12)[0].size == 0
