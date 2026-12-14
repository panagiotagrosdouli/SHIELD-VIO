"""Derive a separately versioned supported chassis; retain the V1 world unchanged."""
from __future__ import annotations

import argparse
import copy
import xml.etree.ElementTree as ET
from pathlib import Path

from scripts.build_gazebo_moving_world import build


def stable_world(base, output):
    build(base, output)
    tree = ET.parse(output)
    link = tree.getroot().find("world/model[@name='shield_lab_robot']/link[@name='base']")
    for tag, name in (("collision", "caster"), ("visual", "caster_visual")):
        existing = link.find(f"{tag}[@name='{name}']")
        if existing is None:
            raise ValueError("missing original rear support")
        front = copy.deepcopy(existing)
        front.set("name", "front_" + name)
        pose = front.find("pose")
        values = pose.text.split()
        if values != ["-0.135", "0", "-0.085", "0", "0", "0"]:
            raise ValueError("unexpected rear support geometry")
        values[0] = "0.135"
        pose.text = " ".join(values)
        link.append(front)
    # No changes to camera/IMU mounting, wheel geometry, command profile or scene.
    ET.indent(tree, space="  ")
    tree.write(output, encoding="utf-8", xml_declaration=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--base", type=Path, default=Path("assets/simulation/shield_lab_robot.sdf"))
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    stable_world(a.base, a.output)
