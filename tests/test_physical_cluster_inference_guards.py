import pytest

from shield_vio.evaluation.cluster_statistics import paired_physical_cluster_bootstrap


def test_equal_parent_weight_not_equal_run_weight():
    a = {"a1": 10., "a2": 10., "a3": 10., "b1": 0.}
    b = dict.fromkeys(a, 0.)
    parents = {"a1": "A", "a2": "A", "a3": "A", "b1": "B"}
    result = paired_physical_cluster_bootstrap(a, b, parents, higher_is_better=False)
    assert result.physical_clusters == 2
    assert result.paired_runs == 4
    assert result.mean_difference == pytest.approx(5.)
    assert result.oriented_effect == pytest.approx(-5.)
    assert result.ci95_low is None
    assert result.ci95_high is None


def test_single_parent_many_runs_does_not_create_interval():
    a = dict.fromkeys(range(100), 1.)
    result = paired_physical_cluster_bootstrap(
        a, dict.fromkeys(a, 2.), dict.fromkeys(a, "same"), higher_is_better=False
    )
    assert result.physical_clusters == 1
    assert result.interval_status == "insufficient_physical_clusters"
    assert result.bootstrap_iterations == 0


def test_unmatched_runs_rejected():
    with pytest.raises(ValueError, match="identity"):
        paired_physical_cluster_bootstrap(
            {"a": 1.}, {"b": 2.}, {"a": "A"}, higher_is_better=True
        )
