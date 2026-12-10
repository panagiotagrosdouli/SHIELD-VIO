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
