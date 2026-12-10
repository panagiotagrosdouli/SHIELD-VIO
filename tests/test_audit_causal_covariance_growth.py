import numpy as np
import pytest

from scripts.audit_causal_covariance_growth import causal_growth, verify_prefix


def test_causal_growth_uses_real_elapsed_time_and_never_future():
    t = np.arange(5, dtype=np.int64) * 500_000_000
    x = np.exp(np.arange(5) * 0.5)
    score, valid = causal_growth(t, x, np.ones(5, dtype=bool))
    assert valid.tolist() == [False, False, True, True, True]
    assert np.allclose(score[valid], 1)
    verify_prefix(t, x, np.ones(5, dtype=bool), score, valid)
    x[-1] = 99999
    changed, _ = causal_growth(t, x, np.ones(5, dtype=bool))
    assert np.array_equal(score[:-1], changed[:-1], equal_nan=True)


def test_no_stale_missing_or_nonpositive_history():
    t = np.array([0, 500_000_000, 1_000_000_000, 2_500_000_000])
    score, valid = causal_growth(t, [0, 2, 3, 4], [True]*4)
    assert not valid.any()
    assert np.isnan(score).all()
    score, valid = causal_growth(t, [1, 2, 3, 4], [False, True, True, True])
    assert not valid.any()


def test_reject_duplicate_time():
    with pytest.raises(ValueError):
        causal_growth([1, 1], [1, 2], [True, True])
