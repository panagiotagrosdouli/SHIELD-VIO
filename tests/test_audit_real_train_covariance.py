import pytest

from scripts.audit_real_train_covariance import collect, metrics


def test_fixed_score_metrics_and_undefined_one_class():
    assert metrics([0, 1], [1, 2])["average_precision"] == 1
    assert metrics([0, 1], [1, 2])["auroc"] == 1
    assert metrics([0, 0], [1, 2])["auroc"] is None
    assert metrics([], [])["prevalence"] is None


def test_missing_snapshot_rejected(tmp_path):
    with pytest.raises(ValueError, match="exact pinned"):
        collect(tmp_path)
