import pytest

from scripts.compare_gazebo_fault_replays import compare


def test_common_support_and_missing_epoch():
    ref = (0., 0., 0.)
    clean = {1: (1., ref), 2: (2., ref), 3: (3., ref), 4: (4., ref)}
    fault = {1: (1., ref), 3: (5., ref)}
    report = compare(clean, fault, 2, 4)
    assert report["pre"]["mean_paired_error_delta_m"] == 0
    assert report["fault"]["clean_rows"] == 2
    assert report["fault"]["common_rows"] == 1
    assert report["fault"]["fault_rmse_m"] == 5
    assert report["post"]["fault_rmse_m"] is None


def test_reject_reference_mismatch_and_no_common():
    with pytest.raises(ValueError, match="different ground truth"):
        compare({1: (1., (0., 0., 0.))}, {1: (1., (1., 0., 0.))}, 2, 4)
    with pytest.raises(ValueError, match="no exact"):
        compare({1: (1., ())}, {2: (1., ())}, 2, 4)
