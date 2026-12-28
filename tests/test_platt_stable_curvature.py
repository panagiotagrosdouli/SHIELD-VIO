"""Numerical regression tests for Platt scaling."""
import numpy as np
import pytest

from shield_vio.failure_detection.calibration import PlattCalibrator


@pytest.mark.parametrize("count", [1000, 10000])
def test_separated_scores_converge(count):
    p = np.repeat([1e-6, 1.0 - 1e-6], count // 2)
    y = np.repeat([0, 1], count // 2)
    model = PlattCalibrator().fit(p, y)
    predictions = model.predict_proba(p)
    assert np.isfinite(predictions).all()
    assert predictions[0] < 0.01
    assert predictions[-1] > 0.99
    assert model.slope_ > 0


def test_single_class_still_rejected():
    with pytest.raises(ValueError, match="both label classes"):
        PlattCalibrator().fit(np.array([0.1, 0.9]), np.array([1, 1]))
