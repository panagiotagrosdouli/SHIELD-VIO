from __future__ import annotations

import hashlib
import json

import pytest

from scripts.audit_development_targets import audit_runs
from scripts.run_euroc_degradation_matrix import plan_conditions


def test_matrix_avoids_duplicate_deterministic_seed_runs():
    conditions = plan_conditions(
        ["imu_noise", "bias_drift", "scale_factor", "axis_failure"],
        [0.3, 0.6, 0.9], [0, 1, 2], 60.0, 20.0,
    )
    assert len(conditions) == 18
    assert len({(name, spec.seed) for name, spec in conditions}) == 18
    assert all(spec.seed == 0 for _, spec in conditions if spec.kind != "imu_noise")


def test_matrix_rejects_duplicate_or_invalid_parameters():
    with pytest.raises(ValueError, match="duplicate"):
        plan_conditions(["imu_noise"], [0.5, 0.5], [0], 60.0, 20.0)
    with pytest.raises(ValueError, match="severity"):
        plan_conditions(["imu_noise"], [0.0], [0], 60.0, 20.0)


def _canonical(root, condition="clean", split="train"):
    root.mkdir()
    target = root / "prediction_targets.csv"
    target.write_text(
        "timestamp_ns,failure_within_1.0s,eligible_1.0s\n"
        "1,1,1\n2,0,1\n3,1,0\n"
    )
    manifest = {
        "dataset": "euroc", "sequence": "MH_01_easy", "estimator": "internal_eskf",
        "degradation_condition": condition, "seed": 0, "split": split,
        "confirmatory": False, "failure_config_sha256": "definition",
        "feature_schema_sha256": "features", "samples": 3, "failure_events": 1,
        "prediction_horizons_seconds": [1.0],
        "artifact_sha256": {target.name: hashlib.sha256(target.read_bytes()).hexdigest()},
    }
    (root / "manifest.json").write_text(json.dumps(manifest))
    return root


def test_audit_counts_eligible_classes_only(tmp_path):
    root = _canonical(tmp_path / "run")
    result = audit_runs([root])
    counts = result["by_split"]["train"]["1.0"]
    assert counts["positive"] == counts["negative"] == counts["excluded"] == 1
    assert counts["positive_fraction"] == 0.5
    assert counts["both_classes_present"]


def test_audit_rejects_duplicate_and_tampered_targets(tmp_path):
    root = _canonical(tmp_path / "run")
    with pytest.raises(ValueError, match="duplicate"):
        audit_runs([root, root])
    (root / "prediction_targets.csv").write_text("tampered")
    with pytest.raises(ValueError, match="checksum"):
        audit_runs([root])


def test_audit_rejects_test_partition(tmp_path):
    root = _canonical(tmp_path / "run", split="test")
    with pytest.raises(ValueError, match="development"):
        audit_runs([root])
