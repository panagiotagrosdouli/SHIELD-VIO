from pathlib import Path

import pytest
import yaml

from scripts.plan_stereo_diversity import plan

CONFIG = Path("configs/paper/stereo_diversity_plan.yaml")


def test_stereo_diversity_design_is_development_only():
    result = plan(CONFIG)
    assert result["planned_new_runs"] == 42
    assert result["sequence_count"] == 6
    assert result["conditions_per_sequence"] == 7
    assert not result["training_authorized"]
    assert not result["test_partition_loaded"]
    assert {r["split"] for r in result["runs"]} == {"train", "calibration", "validation"}
    assert len({(r["sequence"], r["episode"]["id"]) for r in result["runs"]}) == 42


@pytest.mark.parametrize("change", ["test", "duplicate", "tail", "seed", "training"])
def test_stereo_diversity_rejects_unsafe_design(tmp_path, change):
    cfg = yaml.safe_load(CONFIG.read_text())
    if change == "test":
        cfg["sequences"]["train"][0] = "MH_04_difficult"
    elif change == "duplicate":
        cfg["episodes"].append(dict(cfg["episodes"][0]))
    elif change == "tail":
        cfg["episodes"][0]["start_s"] = 75
    elif change == "seed":
        cfg["episodes"][-1]["seed"] = 5
    else:
        cfg["training_authorized"] = True
    path = tmp_path / "bad.yaml"
    path.write_text(yaml.safe_dump(cfg))
    with pytest.raises(ValueError):
        plan(path)
