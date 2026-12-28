import xml.etree.ElementTree as ET
from pathlib import Path

from scripts.build_gazebo_warehouse_world import build


def test_warehouse_world(tmp_path):
    base = Path("assets/simulation/shield_lab_robot.sdf")
    first = tmp_path / "first.sdf"
    second = tmp_path / "second.sdf"
    build(base, first)
    build(base, second)
    assert first.read_bytes() == second.read_bytes()
    world = ET.parse(first).getroot().find("world")
    assert world.find("model[@name='shield_lab_robot']") is not None
    assert world.find("model[@name='crossing_obstacle']") is not None
    racks = [m for m in world.findall("model") if m.get("name", "").startswith("warehouse_rack_")]
    assert len(racks) == 4
    for rack in racks:
        assert rack.findtext("static") == "true"
        assert len(rack.findall("link/collision")) == 6
        assert len(rack.findall("link/visual")) == 6
