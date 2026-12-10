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
    assert set(workflow.get("on", workflow.get(True))) == {"workflow_dispatch"}
    assert workflow["jobs"]["replay"]["needs"] == "gate"
    assert workflow["jobs"]["replay"]["strategy"]["max-parallel"] == 2


def test_incomplete_matrix_blocks_training_and_acceptance(tmp_path):
    result = aggregate(tmp_path)
    assert result["verified_episodes"] == 0
    assert len(result["blocked"]) == 42
    assert not result["matrix_integrity_pass"]
    assert not result["training_authorized"]
    assert not result["test_partition_loaded"]
