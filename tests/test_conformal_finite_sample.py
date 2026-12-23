import numpy as np
import pytest

from shield_vio.failure_detection.conformal import SplitConformalRisk


def test_unattainable_rank_returns_full_outcome_set():
    model = SplitConformalRisk(0.9).fit(np.full(8, 0.1), np.zeros(8))
    result = model.predict(np.array([0.0, 0.5, 1.0]))
    assert result.quantile == 1.0
    np.testing.assert_array_equal(result.lower, np.zeros(3))
    np.testing.assert_array_equal(result.upper, np.ones(3))


def test_attainable_rank_uses_maximum_residual():
    model = SplitConformalRisk(0.9).fit(np.linspace(0.1, 0.9, 9), np.zeros(9))
    assert model.quantile_ == pytest.approx(0.9)


@pytest.mark.parametrize("p,y", [
    ([0.1, np.nan], [0, 1]),
    ([0.1, 0.2], [0, 0.5]),
])
def test_invalid_calibration_rejected(p, y):
    with pytest.raises(ValueError):
        SplitConformalRisk().fit(np.array(p), np.array(y))


def test_coverage_rejects_broadcasting():
    model = SplitConformalRisk().fit(np.full(9, 0.1), np.zeros(9))
    result = model.predict(np.array([0.1, 0.2]))
    with pytest.raises(ValueError):
        model.empirical_coverage(result, np.array([[0], [1]]))
