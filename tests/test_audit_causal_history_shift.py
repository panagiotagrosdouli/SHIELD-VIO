import numpy as np

from scripts.audit_causal_history_shift import causal_delta, describe


def test_causal_prefix_and_missing():
    t = np.arange(60, dtype=np.int64) * 50_000_000
    x = np.arange(60, dtype=float)[:, None]
    obs = np.ones_like(x, dtype=bool)
    obs[5] = False
    d, v = causal_delta(t, x, obs)
    assert not v[:20].any()
    assert v[20, 0] and d[20, 0] == 20
    assert not v[25, 0]
    prefix = causal_delta(t[:40], x[:40], obs[:40])
    assert np.array_equal(prefix[0], d[:40])
    assert np.array_equal(prefix[1], v[:40])


def test_gap_abstains_and_no_future_endpoint():
    t = np.array([0, 500_000_000, 1_200_000_000, 1_500_000_000])
    x = np.arange(4, dtype=float)[:, None]
    d, v = causal_delta(t, x, np.ones_like(x, dtype=bool))
    assert not v[2, 0]
    assert v[3, 0] and d[3, 0] == 2


def test_constant_reference_is_not_a_defined_z_score():
    r = describe(np.ones(5), np.array([1.0, 2.0]))
    assert r["outside_train_range_fraction"] == 0.5
    assert r["abs_training_z_gt_10_fraction"] is None
