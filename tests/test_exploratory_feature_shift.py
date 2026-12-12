import numpy as np
import pytest

from scripts.audit_exploratory_feature_shift import fit_clip_bounds, reliability, shift_summary, FEATURES


def test_training_clip_bounds_and_validation_outliers():
    train = np.arange(100, dtype=float)[:, None]
    low, high = fit_clip_bounds(train)
    assert low == pytest.approx([0.99])
    assert high == pytest.approx([98.01])
    assert np.clip([[-10.], [50.], [1000.]], low, high).ravel() == pytest.approx([0.99, 50., 98.01])


def test_reliability_includes_probability_one_and_empty_bins():
    result = reliability(np.array([0, 1, 0]), np.array([0., 1., 1.]))
    assert result["ece_10_equal_width"] == pytest.approx(1/3)
    assert result["reliability"][-1]["count"] == 2
    assert result["reliability"][1]["positive_fraction"] is None
    with pytest.raises(ValueError):
        reliability(np.array([1]), np.array([1.01]))


def test_shift_summary_reports_train_reference_and_logit_contribution():
    width = len(FEATURES)
    result = shift_summary(np.array([[0.] * width, [12.] * width]),
                           np.zeros(width), np.ones(width), -np.ones(width),
                           np.ones(width), 2 * np.ones(width))
    assert result[FEATURES[-1]] == {"median_training_z": 6., "abs_z_gt_10_fraction": .5,
                                    "outside_training_range_fraction": .5,
                                    "median_logit_contribution": 12.}
