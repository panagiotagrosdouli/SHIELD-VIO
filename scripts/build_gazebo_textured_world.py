"""Development-only scene variant: add a side wall, leave the robot unchanged."""
from __future__ import annotations

import argparse
import random
import xml.etree.ElementTree as ET
from pathlib import Path

from scripts.build_gazebo_stable_world import stable_world


def build(base, output):
    stable_world(base, output)
    tree = ET.parse(output)
    world = tree.getroot().find("world")
    wall = ET.fromstring("""
    <model name="textured_side_wall">
      <static>true</static><pose>2 1.8 0.65 0 0 0</pose>
      <link name="wall">
        <collision name="collision"><geometry><box><size>4 0.08 1.3</size></box></geometry></collision>
        <visual name="wall_body"><geometry><box><size>4 0.08 1.3</size></box></geometry>
          <material><ambient>0.72 0.72 0.72 1</ambient><diffuse>0.72 0.72 0.72 1</diffuse></material>
        </visual>
      </link>
    </model>""")
    link = wall.find("link")
    rng = random.Random(1729)
    # Seeded irregular rectangles: varied location, size and color, not a repeating checkerboard.
    # All panels face the aisle; they are visuals only, no added collision geometry.
    for i in range(20):
        for j in range(7):
            x = -1.9 + 0.20*i + rng.uniform(-0.025, 0.025)
            z = -0.55 + 0.18*j + rng.uniform(-0.025, 0.025)
            w, h = rng.uniform(.06, .14), rng.uniform(.05, .13)
            color = rng.choice(("0.03 0.03 0.03 1", "0.12 0.22 0.36 1",
                                "0.34 0.08 0.03 1", "0.96 0.96 0.96 1"))
            link.append(ET.fromstring(f"""
            <visual name="panel_{i}_{j}">
              <pose>{x:.6f} -0.042 {z:.6f} 0 0 0</pose>
              <geometry><box><size>{w:.6f} 0.003 {h:.6f}</size></box></geometry>
              <material><ambient>{color}</ambient><diffuse>{color}</diffuse></material>
            </visual>"""))
    world.append(wall)
    ET.indent(tree, space="  ")
    tree.write(output, encoding="utf-8", xml_declaration=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--base", type=Path, default=Path("assets/simulation/shield_lab_robot.sdf"))
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    build(a.base, a.output)
