from pathlib import Path

import pytest
import yaml

from scripts.resolve_stereo_episode import CONFIG, resolve


def test_resolve_registered_episode_and_legacy_identity():
    result = resolve("MH_02_easy", "bias_drift_medium")
    assert result["condition"] == "bias_drift_severity_0.4_start_60.0_duration_15.0"
    assert result["episode"]["seed"] == 0
    assert result["timing_audit_run"] == 48639761539
    assert result["split"] == "train"
    assert not result["training_authorized"]
    legacy = resolve("MH_02_easy", "legacy_noise")
    assert legacy["condition"] == "imu_noise_severity_0.6_start_60.0_duration_20.0"
    assert legacy["episode"]["seed"] == 42


@pytest.mark.parametrize("sequence, episode", [
    ("MH_04_difficult", "bias_drift_medium"),
    ("MH_02_easy", "unknown"),
])
def test_unregistered_selection_is_rejected(sequence, episode):
    with pytest.raises(ValueError):
        resolve(sequence, episode)


def test_modified_plan_requires_new_audit(tmp_path):
    path = tmp_path / "changed.yaml"
    path.write_text(CONFIG.read_text() + "\n# changed\n")
    with pytest.raises(ValueError, match="timing-audited"):
        resolve("MH_02_easy", "bias_drift_medium", path)


def test_pilot_is_bounded_and_gated():
    workflow = yaml.safe_load(Path(".github/workflows/openvins-diversity-pilot.yml").read_text())
    job = workflow["jobs"]["pilot"]
    assert job["needs"] == "audit-gate"
    assert job["with"] == {"sequence": "MH_02_easy", "episode_id": "bias_drift_medium"}


def test_verify_receipt_links_rejects_mismatched_episode_and_unfrozen_source(tmp_path):
    import json

    from scripts.resolve_stereo_episode import sha, verify

    def write(name, value):
        (tmp_path / name).write_text(json.dumps(value))

    selection = resolve("MH_02_easy", "bias_drift_medium")
    episode = dict(selection["episode"])
    episode.pop("id")
    write("portable_acquisition_manifest.json", {})
    acquisition = {
        "sequence": "MH_02_easy", "split": "train", "confirmatory": False,
        "checksum_status": "predeclared_verified",
        "conversion_manifest_sha256": sha(tmp_path / "portable_acquisition_manifest.json"),
    }
    write("development_acquisition_receipt.json", acquisition)
    clean = {"confirmatory": False, "ground_truth_in_bag": False,
             "source_receipt_sha256": sha(tmp_path / "development_acquisition_receipt.json"),
             "first_imu_ns": 10, "last_imu_ns": 80_000_000_010,
             "bag_sha256": "clean", "imu_samples": 100}
    write("clean_bag_receipt.json", clean)
    degradation = {
        "confirmatory": False, "source_sequence": "MH_02_easy", "episode": episode,
        "origin_ns": 10, "episode_clock": "seconds_since_first_imu_sample",
        "predictor_input": False, "timestamps_preserved": True,
        "perturbed_samples": 15, "total_samples": 100, "output_imu_sha256": "degraded",
    }
    write("degradation_receipt.json", degradation)
    write("noise_bag_receipt.json", {
        "confirmatory": False, "source_bag_sha256": "clean",
        "degraded_imu_sha256": "degraded", "imu_samples": 100, "changed_messages": 14,
    })
    assert verify(selection, tmp_path)["receipt_links_verified"]
    write("degradation_receipt.json", {**degradation, "origin_ns": 11})
    with pytest.raises(ValueError, match="provenance"):
        verify(selection, tmp_path)
    write("degradation_receipt.json", degradation)
    write("development_acquisition_receipt.json", {**acquisition, "checksum_status": "observed_unfrozen"})
    clean["source_receipt_sha256"] = sha(tmp_path / "development_acquisition_receipt.json")
    write("clean_bag_receipt.json", clean)
    with pytest.raises(ValueError, match="provenance"):
        verify(selection, tmp_path)
