from pathlib import Path

import pytest
import yaml

from scripts.verify_new_stereo_source import REMAINING, aggregate, verify


def test_scope_and_workflow_matrix():
    registry = yaml.safe_load(Path("configs/paper/euroc_development_sources.yaml").read_text())
    assert set(REMAINING) == set(registry["sequences"]) - {"MH_02_easy"}
    workflow = yaml.safe_load(Path(".github/workflows/verify-remaining-stereo-sources.yml").read_text())
    job = workflow["jobs"]["verify-source"]
    assert job["strategy"]["matrix"]["sequence"] == list(REMAINING)
    assert job["strategy"]["max-parallel"] == 2


def test_missing_sources_block_aggregate(tmp_path):
    report = aggregate(tmp_path)
    assert report["verified_sources"] == 0
    assert len(report["blocked"]) == 5
    assert not report["all_remaining_verified"]
    assert not report["training_authorized"]


def test_unregistered_source_rejected(tmp_path):
    with pytest.raises(ValueError, match="remaining"):
        verify(tmp_path, "MH_04_difficult")
