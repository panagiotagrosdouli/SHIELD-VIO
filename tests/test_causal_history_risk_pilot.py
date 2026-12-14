import numpy as np
import pytest

from scripts.run_causal_history_risk_pilot import feature_names, representations


def fixture():
    t = np.arange(6, dtype=np.int64) * 1_000_000_000
    x = np.arange(12, dtype=float).reshape(6, 2)
    obs = np.ones_like(x, dtype=bool)
    eligible = np.array([False, False, True, True, True, True])
    return t, x, obs, eligible


def test_representations_are_matched_and_causal():
    t, x, obs, eligible = fixture()
    m, support = representations(t, x, obs, eligible)
    assert np.array_equal(m["RAW"], x)
    assert np.array_equal(m["DELTA"][1:], np.full((5, 2), 2.0))
    assert m["RAW-DELTA"].shape == (6, 4)
    assert support.tolist() == [False, True, True, True, True, True]
    changed = x.copy()
    changed[-1] += 200
    other, _ = representations(t, changed, obs, eligible)
    for k in m:
        np.testing.assert_array_equal(m[k][:-1], other[k][:-1])


def test_missing_previous_score_fails_closed():
    t, x, obs, eligible = fixture()
    obs[0, 0] = False
    with pytest.raises(ValueError, match="crossing predecessor"):
        representations(t, x, obs, eligible)


def test_missing_current_score_fails_closed():
    t, x, obs, eligible = fixture()
    obs[4, 0] = False
    with pytest.raises(ValueError, match="incomplete matched"):
        representations(t, x, obs, eligible)


def test_feature_names_are_fixed_and_unique():
    assert len(feature_names("RAW")) == len(feature_names("DELTA")) == 6
    assert len(set(feature_names("RAW-DELTA"))) == 12
    with pytest.raises(ValueError):
        feature_names("other")
