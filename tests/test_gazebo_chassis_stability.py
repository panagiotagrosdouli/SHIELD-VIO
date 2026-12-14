import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np

from scripts.audit_gazebo_chassis_stability import statistics
from scripts.build_gazebo_stable_world import stable_world


def test_tilt_invariant_to_yaw_and_impulse_detected():
    assert statistics([[1,0,0,0],[0,0,0,1]], [[0,0,9.8],[0,0,9.8]])["passed"]
    angle = np.radians(24)/2
    assert not statistics([[1,0,0,0],[np.cos(angle),0,np.sin(angle),0]], [[0,0,9.8],[0,0,9.8]])["passed"]
    assert not statistics([[1,0,0,0],[1,0,0,0]], [[0,0,9.8],[0,0,171]])["passed"]


def test_separate_support_geometry(tmp_path):
    p = tmp_path / "stable.sdf"
    stable_world(Path("assets/simulation/shield_lab_robot.sdf"), p)
    link = ET.parse(p).getroot().find("world/model[@name='shield_lab_robot']/link[@name='base']")
    assert link.findtext("collision[@name='caster']/pose").startswith("-0.135")
    assert link.findtext("collision[@name='front_caster']/pose") == "0.135 0 -0.085 0 0 0"
    assert len(link.findall("sensor")) == 3
