import numpy as np
import pytest

pytest.importorskip("sklearn")

from scripts.run_fixed_tree_pilot import fit_tree, tree_record


def test_tree_deterministic_and_finite():
    x = np.arange(240, dtype=float).reshape(-1, 1)
    y = (x[:, 0] > 120).astype(int)
    a, b = fit_tree(x, y), fit_tree(x, y)
    p = a.predict_proba(x)[:, 1]
    assert np.isfinite(p).all()
    assert p[-1] > p[0]
    np.testing.assert_array_equal(p, b.predict_proba(x)[:, 1])
    assert len(tree_record(a)["trees"]) == 50


def test_reject_single_class_and_nan():
    with pytest.raises(ValueError):
        fit_tree(np.ones((10, 1)), np.ones(10))
    with pytest.raises(ValueError):
        fit_tree(np.array([[np.nan], [1.0]]), np.array([0, 1]))
