import numpy as np
import pytest

from scripts.audit_baseline_signal_support import signal_score


def test_missing_signal_is_not_a_zero_risk_score():
    names = ("signal", "signal__missing")
    score, valid = signal_score([[0, 0], [0, 1], [4, 0]], names, "signal", -1)
    assert valid.tolist() == [True, False, True]
    assert score[0] == 0
    assert np.isnan(score[1])
    assert score[2] == -4


@pytest.mark.parametrize("features", [[[1, 1]], [[0, 0.5]], [[np.inf, 0]]])
def test_invalid_missing_encoding_rejected(features):
    with pytest.raises(ValueError):
        signal_score(features, ("signal", "signal__missing"), "signal", 1)
