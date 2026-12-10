from pathlib import Path
import hashlib
import json
from types import SimpleNamespace

import numpy as np
import pytest

from scripts import audit_preinjection_pair as module


def test_matched_features_and_horizon_boundary(tmp_path: Path, monkeypatch):
    clean, degraded = tmp_path / "clean", tmp_path / "degraded"
    clean.mkdir()
    degraded.mkdir()
    failure = tmp_path / "failure.yaml"
    failure.write_text("fixture")
    common = {"dataset": "euroc", "sequence": "MH_01_easy", "estimator": "openvins",
              "split": "train", "failure_config_sha256": hashlib.sha256(failure.read_bytes()).hexdigest(),
              "failure_definition_id": "SHIELD_VIO_FAILURE_V3", "feature_schema_sha256": "fixture"}
    (clean / "manifest.json").write_text(json.dumps({**common, "degradation_condition": "clean", "seed": 0}))
    (degraded / "manifest.json").write_text(json.dumps({
        **common, "degradation_condition": "imu_noise_severity_0.6_start_4.0_duration_2.0", "seed": 42,
    }))
    receipt = tmp_path / "receipt.json"
    receipt.write_text(json.dumps({
        "confirmatory": False, "predictor_input": False, "episode_clock": "seconds_since_first_imu_sample",
        "timestamps_preserved": True, "perturbed_samples": 10, "origin_ns": 0, "source_sequence": "MH_01_easy",
        "episode": {"kind": "imu_noise", "severity": 0.6, "start_s": 4., "duration_s": 2., "seed": 42},
    }))
    def run(times, values, labels, onsets):
        return SimpleNamespace(
            sequence="MH_01_easy", estimator="openvins",
            timestamps_ns=np.array(times, dtype=np.int64) * 1_000_000_000,
            features=np.array(values, dtype=float).reshape(-1, 1), feature_names=("nis",),
            labels=np.array(labels, dtype=bool), eligible_mask=np.ones(len(times), dtype=bool),
            events=SimpleNamespace(onsets_ns=np.array(onsets, dtype=np.int64) * 1_000_000_000),
        )
    a = run([0, 1, 2, 3, 4], [1, 2, 3, 4, 5], [0, 0, 0, 0, 0], [])
    b = run([0, 1, 3, 4], [1, 9, 4, 8], [0, 1, 1, 1], [4])
    monkeypatch.setattr(module, "load_paper_split", lambda _: None)
    monkeypatch.setattr(module, "load_canonical_prediction_run",
                        lambda path, **kwargs: a if path == clean else b)
    report = module.audit(clean, degraded, receipt, tmp_path / "split.yaml", failure)
    assert report["matched_preinjection_samples"] == 3
    assert report["unmatched_clean_preinjection_samples"] == 1
    assert report["rows_with_feature_difference"] == 1
    assert report["jointly_eligible_preinjection_targets"] == 2
    assert report["label_disagreements"] == 1
    assert report["degraded_event_onsets_s"] == [0.]
    assert report["training_eligible"] is False
    failure.write_text("wrong")
    with pytest.raises(ValueError, match="unchanged development V3"):
        module.audit(clean, degraded, receipt, tmp_path / "split.yaml", failure)
