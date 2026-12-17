import numpy as np
import pytest

from shield_vio.health.missingness import MissingnessPreprocessor


def test_training_only_and_true_zero_distinct_from_missing():
    x = np.array([[0., 10.], [2., np.nan], [4., 30.]])
    mask = np.array([[True, True], [True, False], [True, True]])
    model = MissingnessPreprocessor.fit(x, mask, split="train")
    np.testing.assert_array_equal(model.median, [2., 20.])
    np.testing.assert_array_equal(model.fit_observed_count, [3, 2])
    z = model.transform(np.array([[0., 0.], [0., np.inf]]),
                        np.array([[True, True], [False, False]]))
    assert z[0, 0] == -1. and z[0, 2] == 0.
    np.testing.assert_array_equal(z[1], [0., 0., 1., 1.])
    with pytest.raises(ValueError):
        MissingnessPreprocessor.fit(x, mask, split="validation")


def test_transform_does_not_refit_and_is_prefix_invariant():
    x = np.array([[1.], [2.], [3.]])
    model = MissingnessPreprocessor.fit(x, np.ones_like(x, dtype=bool), split="train")
    data = np.array([[100.], [np.nan], [10000.]])
    mask = np.array([[True], [False], [True]])
    full = model.transform(data, mask)
    np.testing.assert_array_equal(full[:2], model.transform(data[:2], mask[:2]))
    np.testing.assert_array_equal(model.median, [2.])
    assert full[0, 0] == 98.


def test_absent_training_feature_or_invalid_observation_rejected():
    with pytest.raises(ValueError):
        MissingnessPreprocessor.fit([[1., 2.]], [[True, False]], split="train")
    with pytest.raises(ValueError):
        MissingnessPreprocessor.fit([[np.nan]], [[True]], split="train")
    with pytest.raises(ValueError):
        MissingnessPreprocessor.fit([[1.]], [[1]], split="train")
