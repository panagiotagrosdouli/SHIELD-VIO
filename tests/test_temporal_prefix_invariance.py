import numpy as np
import pytest

from shield_vio.health.temporal import build_trailing_features


def test_future_mutation_cannot_change_past_features():
    t = np.arange(20, dtype=np.int64) * 100_000_000
    x = np.arange(20, dtype=float)
    valid = np.ones(20, dtype=bool)
    valid[3] = False
    prefix = build_trailing_features(t[:10], x[:10], valid[:10], signal_name="nis")
    x[10:] = 1e6
    valid[10:] = False
    full = build_trailing_features(t, x, valid, signal_name="nis")
    assert prefix.feature_names == full.feature_names
    np.testing.assert_array_equal(prefix.values, full.values[:10])
    np.testing.assert_array_equal(prefix.max_source_timestamps_ns, full.max_source_timestamps_ns[:10])


def test_nonfinite_valid_sample_rejected():
    with pytest.raises(ValueError, match="finite"):
        build_trailing_features(np.array([0, 1]), np.array([1., np.nan]),
                                np.ones(2, dtype=bool), signal_name="nis")
