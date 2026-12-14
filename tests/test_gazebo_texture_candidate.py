from pathlib import Path
import xml.etree.ElementTree as ET

from scripts.build_gazebo_stable_world import stable_world
from scripts.build_gazebo_textured_world import build
from scripts.audit_gazebo_texture_candidate import longest_zero_run, verify_scene


def test_wall_only_and_deterministic(tmp_path):
    a, b, c = [tmp_path / x for x in ("a", "b", "c")]
    p = Path("assets/simulation/shield_lab_robot.sdf")
    for root in (a, b, c):
        (root / "generated").mkdir(parents=True)
    stable_world(p, a / "generated/sensor_lab.sdf")
    for root in (b, c):
        build(p, root / "generated/sensor_lab.sdf")
    verify_scene(a, b)
    assert (b / "generated/sensor_lab.sdf").read_bytes() == (c / "generated/sensor_lab.sdf").read_bytes()
    wall = ET.parse(b / "generated/sensor_lab.sdf").getroot().find("world/model[@name='textured_side_wall']")
    assert len(wall.findall("link/visual")) == 141


def test_gap_not_total_zero_count():
    rows = [{"geometry_matches": n} for n in (0, 0, 1, 0, 0, 0, 3, 0)]
    assert longest_zero_run(rows) == 3
