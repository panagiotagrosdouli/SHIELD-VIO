import pytest
import yaml

from scripts.preflight_mh01_stereo_source import SMOKE, PINNED_SHA, source_plan


def test_pinned_missing_training_source():
    result = source_plan()
    assert result["sequence"] == "MH_01_easy"
    assert result["split"] == "train"
    assert result["source_sha256"] == PINNED_SHA
    assert not result["training_authorized"]
    assert not result["test_partition_loaded"]


@pytest.mark.parametrize("change", ["sequence", "split", "sha256", "url"])
def test_reject_modified_source(tmp_path, change):
    config = yaml.safe_load(SMOKE.read_text())
    if change in ("sequence", "split"):
        config[change] = "test"
    else:
        config["source"][change] = "invalid"
    path = tmp_path / "smoke.yaml"
    path.write_text(yaml.safe_dump(config))
    with pytest.raises(ValueError, match="source provenance"):
        source_plan(smoke=path)
