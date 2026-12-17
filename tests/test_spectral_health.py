import numpy as np
import pytest

from shield_vio.health.spectral import trailing_velocity_spectrum


def test_constant_velocity_has_zero_ac_power():
    t = np.arange(64) * 50_000_000
    v = np.ones((64, 3))
    x, valid = trailing_velocity_spectrum(t, v, np.ones(64, dtype=bool))
    assert not valid[:31].any()
    assert np.isnan(x[:31]).all()
    assert valid[31:].all()
    np.testing.assert_array_equal(x[31:], 0)


def test_single_frequency_and_prefix_invariance():
    t = np.arange(96) * 50_000_000
    v = np.zeros((96, 3))
    v[:, 0] = np.sin(2 * np.pi * np.arange(96) / 8)
    ok = np.ones(96, dtype=bool)
    a, mask = trailing_velocity_spectrum(t, v, ok)
    np.testing.assert_allclose(a[mask, 0], 0.5, atol=1e-12)
    np.testing.assert_allclose(a[mask, 1], 0.0, atol=1e-12)
    v[64:] = 999
    b, _ = trailing_velocity_spectrum(t, v, ok)
    np.testing.assert_allclose(a[:64], b[:64], equal_nan=True)


def test_gap_and_invalid_sample_are_not_bridged():
    t = np.arange(100) * 50_000_000
    t[50:] += 500_000_000
    v = np.zeros((100, 3))
    ok = np.ones(100, dtype=bool)
    ok[90] = False
    x, mask = trailing_velocity_spectrum(t, v, ok)
    assert not mask[50:81].any()
    assert mask[81:90].all()
    assert not mask[90:].any()
    assert np.isnan(x[~mask]).all()


def test_invalid_inputs_fail():
    with pytest.raises(ValueError):
        trailing_velocity_spectrum(np.array([1, 1]), np.zeros((2, 3)), np.ones(2))
