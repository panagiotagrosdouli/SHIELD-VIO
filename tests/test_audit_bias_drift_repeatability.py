from types import SimpleNamespace

import numpy as np
import pytest

from scripts.audit_bias_drift_repeatability import compare_runs, same_sensor_subsets


def sample():
    return SimpleNamespace(
        dataset="euroc", sequence="MH_02_easy", estimator="openvins", split="train",
        degradation_condition="clean", seed=0, feature_names=("x",),
        timestamps_ns=np.array([1, 2]), features=np.array([[1.0], [2.0]]),
        labels=np.array([False, True]), eligible_mask=np.array([True, True]),
        events=SimpleNamespace(onsets_ns=np.array([3]), offsets_ns=np.array([4])))


def test_repeat_equal_and_disagreement_detected():
    a, b = sample(), sample()
    assert compare_runs(a, b)["pass"]
    b.features[0, 0] += 1e-9
    result = compare_runs(a, b)
    assert result["pass"]
    assert not result["features_bitwise_value_equal"]
    b.labels[0] = True
    assert not compare_runs(a, b)["pass"]


def test_timestamp_mismatch_blocks():
    a, b = sample(), sample()
    b.timestamps_ns[0] = 0
    assert not compare_runs(a, b)["pass"]


def test_source_receipt_uses_combined_cam0_imu_digest():
    a = {"cam0_imu_subset_sha256": "a", "cam1_subset_sha256": "b"}
    assert same_sensor_subsets(a, dict(a))
    assert not same_sensor_subsets(a, dict(a, cam1_subset_sha256="c"))
    with pytest.raises(KeyError):
        same_sensor_subsets(a, {"cam1_subset_sha256": "b"})
