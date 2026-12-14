import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
import pytest

from scripts.build_gazebo_moving_world import build
from shield_vio.ros2.moving_capture import command, validate_truth


def test_frozen_motion_profile():
    assert command(0) == command(18) == (0, 0)
    assert command(4) == (0.12, 0)
    assert command(7) == (0.12, 0.35)
    assert command(10) == (0.12, -0.35)
    assert command(14) == (0.12, 0)


def test_reference_must_have_actual_motion():
    t = np.arange(101, dtype=np.int64) * 20_000_000
    x = np.zeros((len(t), 7))
    x[:, 3] = 1
    x[:, 0] = np.linspace(0, 1, len(t))
    assert validate_truth(t, x, t[1], t[-2]) == pytest.approx(0.98)
    with pytest.raises(ValueError):
        validate_truth(t[10:], x[10:], t[1], t[-2])
    x[:, 0] = 0
    with pytest.raises(ValueError):
        validate_truth(t, x, t[1], t[-2])


def test_world_reference_is_model_only(tmp_path):
    p = tmp_path / "moving.sdf"
    build(Path("assets/simulation/shield_lab_robot.sdf"), p)
    root = ET.parse(p).getroot()
    plugin = root.find(".//plugin[@name='gz::sim::systems::PosePublisher']")
    assert plugin.findtext("publish_model_pose") == "true"
    assert plugin.findtext("publish_link_pose") == "false"
    assert len(root.findall(".//sensor")) == 3
    assert len([v for v in root.findall(".//visual") if v.attrib["name"].startswith("texture_")]) == 120
