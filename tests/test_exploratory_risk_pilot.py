from types import SimpleNamespace

import numpy as np
import pytest

from scripts.run_exploratory_risk_pilot import FEATURES, feature_matrix, probability_metrics, ranking


def test_pilot_fixed_feature_schema_rejects_missing():
    names = (FEATURES[0], FEATURES[0] + "__missing")
    run = SimpleNamespace(feature_names=names, features=np.array([[2., 0.], [3., 0.]]))
    assert feature_matrix(run, FEATURES[:1]).tolist() == [[2.], [3.]]
    run.features[1, 1] = 1
    with pytest.raises(ValueError, match="observed"):
        feature_matrix(run, FEATURES[:1])


def test_metrics_handle_single_class_without_inventing_discrimination():
    assert ranking(np.array([0, 0], dtype=bool), np.array([0.1, 0.2])) == {
        "auprc": None, "auroc": None}
    assert probability_metrics(np.array([0, 1]), np.array([0.2, 0.8]))["brier"] == pytest.approx(0.04)
