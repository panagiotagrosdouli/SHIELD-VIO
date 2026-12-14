import numpy as np
import pytest

from scripts.evaluate_ros2_slam import compare


def test_compare_metric_trajectories_on_same_stamps():
    t = [1_000_000_000 * i for i in range(1, 6)]
    truth = {s: np.array([i, i * i, 0.]) for i, s in enumerate(t)}
    raw = {s: p * 1.3 for s, p in truth.items()}
    optimized = {s: p + [2., 3., 4.] for s, p in truth.items()}
    result = compare(raw, optimized, truth, t)
    assert result["shared_source_samples"] == 5
    assert result["relative_displacement_pairs"] == 4
    assert result["raw_odom"]["ate_rmse_m"] > 0.1
    assert result["optimized_graph"]["ate_rmse_m"] < 1e-8


def test_no_interpolation_across_large_truth_gap():
    t = [1_000_000_000 * i for i in range(1, 6)]
    truth = {t[0]: [0., 0., 0.], t[-1]: [4., 0., 0.]}
    estimate = {s: np.array([i, 0., 0.]) for i, s in enumerate(t)}
    with pytest.raises(ValueError, match="fewer than three"):
        compare(estimate, estimate, truth, t)
