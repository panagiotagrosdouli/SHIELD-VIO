from pathlib import Path

import yaml

from scripts.audit_diversity_matrix import aggregate, items


def test_exact_registered_matrix_and_manual_gate():
    matrix = items()
    assert len(matrix) == 42
    assert len({(r["sequence"], r["episode_id"]) for r in matrix}) == 42
    assert len({r["sequence"] for r in matrix}) == 6
    assert len({r["episode_id"] for r in matrix}) == 7
    workflow = yaml.safe_load(Path(".github/workflows/openvins-diversity-matrix.yml").read_text())
    triggers = workflow.get("on", workflow.get(True))
    assert set(triggers) == {"workflow_dispatch", "push"}
    assert triggers["push"]["branches"] == ["main"]
    assert triggers["push"]["paths"] == ["configs/paper/stereo_diversity_launch_20261210.json"]
    assert workflow["jobs"]["replay"]["needs"] == "gate"
    assert workflow["jobs"]["replay"]["strategy"]["max-parallel"] == 2


def test_incomplete_matrix_blocks_training_and_acceptance(tmp_path):
    result = aggregate(tmp_path)
    assert result["verified_episodes"] == 0
    assert len(result["blocked"]) == 42
    assert not result["matrix_integrity_pass"]
    assert not result["training_authorized"]
    assert not result["test_partition_loaded"]


def test_explicit_launch_receipt_is_development_only():
    import json

    receipt = json.loads(Path("configs/paper/stereo_diversity_launch_20261210.json").read_text())
    assert receipt["pilot_run_id"] == "48641252275"
    assert receipt["pilot_artifact_id"] == "16461410138"
    assert receipt["pilot_artifact_sha256"] == "8ca2972a1b689f3f4e3978deb659f88298864c1230854fd4bd777aa312ed1c08"
    assert receipt["scope"] == "development_only"
    assert receipt["training_authorized"] is False
    assert receipt["test_partition_loaded"] is False
