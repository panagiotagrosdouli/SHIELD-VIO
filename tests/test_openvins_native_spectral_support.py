import numpy as np

from scripts.audit_openvins_native_spectral_support import causal_spectral, support


def test_spectral_availability_lags_current_state():
    t = np.arange(70, dtype=np.int64) * 50_000_000 + 1_000_000_000
    v = np.ones((70, 3))
    x, ok, src = causal_spectral(t, t, v)
    assert not ok[:32].any()
    assert ok[32:].all()
    np.testing.assert_array_equal(src[32:], t[31:-1])
    np.testing.assert_array_equal(x, 0)
    assert support(np.column_stack((ok, ok)))["all_observed_rows"] == 38


def test_spectral_prefix_and_stale_state():
    t = np.arange(70, dtype=np.int64) * 50_000_000 + 1_000_000_000
    v = np.random.default_rng(7).normal(size=(70, 3))
    full = causal_spectral(t, t, v)
    prefix = causal_spectral(t[:50], t[:50], v[:50])
    for a, b in zip(full, prefix, strict=True):
        np.testing.assert_array_equal(a[:50], b)
    x, ok, src = causal_spectral(np.array([t[-1] + 200_000_000]), t, v)
    assert not ok[0] and src[0] == -1
    np.testing.assert_array_equal(x, 0)
