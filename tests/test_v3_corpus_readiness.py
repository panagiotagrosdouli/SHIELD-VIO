from __future__ import annotations

import hashlib
import json
from pathlib import Path

import yaml

from scripts.check_v3_corpus_readiness import assess


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _split(path: Path) -> Path:
    path.write_text(yaml.safe_dump({
        "train": [{"dataset": "euroc", "sequence": "a"}],
        "calibration": [{"dataset": "euroc", "sequence": "b"}],
        "validation": [{"dataset": "euroc", "sequence": "c"}],
        "test": [{"dataset": "euroc", "sequence": "sealed"}],
    }))
    return path


def _run(root: Path, sequence: str, partition: str, failure: Path,
         *, both: bool = True, estimator: str = "openvins") -> Path:
    path = root / sequence
    path.mkdir(parents=True)
    (path / "prediction_dataset.csv").write_text("timestamp_ns,nis\n1,0.2\n2,0.3\n3,0.5\n")
    (path / "prediction_targets.csv").write_text(
        "timestamp_ns,failure_within_2.0s,eligible_2.0s\n"
        f"1,{0 if both else 1},1\n2,1,1\n3,0,0\n"
    )
    (path / "failure_events.csv").write_text("event_id,onset_ns,offset_ns\n1,3,3\n")
    manifest = {
        "schema_version": "SHIELD_VIO_PUBLIC_CANONICAL_V2",
        "dataset": "euroc", "sequence": sequence, "estimator": estimator,
        "degradation_condition": "noise", "seed": 42,
        "confirmatory": False, "ground_truth_is_predictor": False,
        "evidence_level": "PUBLIC_DATASET_DEVELOPMENT",
        "failure_config_sha256": _sha(failure),
        "feature_schema_sha256": "fixture",
        "artifact_sha256": {p.name: _sha(p) for p in path.glob("*.csv")},
    }
    (path / "canonical_manifest.json").write_text(json.dumps(manifest))
    (path / "manifest.json").write_text(json.dumps({
        **manifest, "split": partition, "test_partition_loaded": False,
    }))
    return path


def test_preflight_reports_partial_and_single_class_without_test_access(tmp_path: Path):
    split = _split(tmp_path / "splits.yaml")
    failure = tmp_path / "failure.yaml"
    failure.write_text("fixture")
    root = tmp_path / "runs"
    _run(root, "a", "train", failure, both=False)
    (root / "sealed").mkdir()
    (root / "sealed/canonical_manifest.json").write_text("invalid json")
    report = assess(root, split, failure)
    assert report["partitions"]["train"]["positive_windows"] == 2
    assert report["partitions"]["train"]["negative_windows"] == 0
    assert report["partitions"]["calibration"]["missing_sequences"] == ["b"]
    assert report["minimum_data_checks_pass"] is False
    assert report["training_authorized"] is False
    assert report["test_partition_loaded"] is False


def test_preflight_passes_minimum_checks_but_never_authorizes_fit(tmp_path: Path):
    split = _split(tmp_path / "splits.yaml")
    failure = tmp_path / "failure.yaml"
    failure.write_text("fixture")
    root = tmp_path / "runs"
    for sequence, partition in zip("abc", ("train", "calibration", "validation")):
        _run(root, sequence, partition, failure)
    report = assess(root, split, failure)
    assert report["minimum_data_checks_pass"] is True
    assert report["training_authorized"] is False
    assert report["partitions"]["validation"]["sequences_with_positive"] == ["c"]
    failure.write_text("changed failure definition")
    report = assess(root, split, failure)
    assert not report["minimum_data_checks_pass"]
    assert "failure definition hash mismatch" in report["partitions"]["train"]["invalid_runs"][0]["reason"]


def test_preflight_rejects_mixed_estimator_and_tampered_targets(tmp_path: Path):
    split = _split(tmp_path / "splits.yaml")
    failure = tmp_path / "failure.yaml"
    failure.write_text("fixture")
    root = tmp_path / "runs"
    _run(root, "a", "train", failure, estimator="internal_eskf")
    path = _run(root, "b", "calibration", failure)
    (path / "prediction_targets.csv").write_text("tampered")
    report = assess(root, split, failure)
    assert not report["minimum_data_checks_pass"]
    assert "estimator mismatch" in report["partitions"]["train"]["invalid_runs"][0]["reason"]
    assert "checksum mismatch" in report["partitions"]["calibration"]["invalid_runs"][0]["reason"]
