from pathlib import Path

import pytest
import yaml

from scripts.materialize_predictor_corpus import PARTIAL, prepare


def test_partial_fixture_is_bounded_and_workflow_does_not_fit():
    assert PARTIAL == (("MH_02_easy", "noise_low_early"), ("MH_02_easy", "noise_medium_late"))
    workflow = yaml.safe_load(Path(".github/workflows/predictor-corpus-materialization.yml").read_text())
    assert workflow["permissions"] == {"contents": "read", "actions": "read"}
    commands = "\n".join(step.get("run", "") for step in workflow["jobs"]["verify"]["steps"])
    assert "fit_development_bundle" not in commands
    assert "--partial" in commands


def test_incomplete_or_unexpected_sources_block_before_copy(tmp_path):
    base, expanded, output = (tmp_path / n for n in ("base", "expanded", "out"))
    base.mkdir()
    expanded.mkdir()
    with pytest.raises(ValueError, match="expanded corpus"):
        prepare(base, expanded, output, partial=True)
    assert not output.exists()
    for seq, episode in PARTIAL:
        (expanded / f"openvins-stereo-{seq}-{episode}").mkdir()
    with pytest.raises(ValueError, match="baseline corpus"):
        prepare(base, expanded, output, partial=True)
    assert not output.exists()
