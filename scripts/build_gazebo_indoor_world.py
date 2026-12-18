"""Build a self-contained two-room Gazebo Harmonic indoor research scene.

Reuses the validated chassis, sensors, topics, moving obstacle and physics.
Only appearance and additional static scene geometry change.
"""

from __future__ import annotations

import argparse
import random
import xml.etree.ElementTree as ET
from pathlib import Path

from scripts.build_gazebo_mission_world import build as build_lab

# y=1.6 partition; two 1.6 m doorways centered at x=1.0 and 4.8.
PARTITION_SEGMENTS = ((-0.9, 2.2), (2.9, 2.2), (6.8, 2.4))
WALL_COLORS = ("0.10 0.20 0.28 1", "0.91 0.84 0.62 1", "0.20 0.48 0.53 1",
               "0.67 0.28 0.17 1", "0.84 0.87 0.88 1")


def visual_box(link, name, pose, size, color):
    visual = ET.SubElement(link, "visual", name=name)
    ET.SubElement(visual, "pose").text = pose
    ET.SubElement(ET.SubElement(ET.SubElement(visual, "geometry"), "box"), "size").text = size
    material = ET.SubElement(visual, "material")
    ET.SubElement(material, "ambient").text = color
    ET.SubElement(material, "diffuse").text = color
    return visual


def physical_box(world, name, x, y, z, length, width, height, color):
    model = ET.SubElement(world, "model", name=name)
    ET.SubElement(model, "static").text = "true"
    ET.SubElement(model, "pose").text = f"{x} {y} {z} 0 0 0"
    link = ET.SubElement(model, "link", name="body")
    size = f"{length} {width} {height}"
    collision = ET.SubElement(link, "collision", name="collision")
    ET.SubElement(ET.SubElement(ET.SubElement(collision, "geometry"), "box"), "size").text = size
    visual_box(link, "body", "0 0 0 0 0 0", size, color)
    return link


def decorate_wall(link, length, rng, width=0.12):
    """Asymmetric high-contrast shapes on both faces; no texture network assets."""
    for face in (-1, 1):
        for i in range(max(1, int(length * 4))):
            x = -length / 2 + (i + 0.5) * length / max(1, int(length * 4))
            for j in range(3):
                z = -0.56 + j * 0.42 + rng.uniform(-0.04, 0.04)
                w, h = rng.uniform(0.055, 0.17), rng.uniform(0.09, 0.29)
                visual_box(link, f"feature_{face}_{i}_{j}",
                           f"{x} {face * (width / 2 + 0.002)} {z} 0 0 0",
                           f"{w} 0.003 {h}", rng.choice(WALL_COLORS))


def build(base: Path, output: Path, seed: int = 1729):
    build_lab(base, output, seed)
    tree = ET.parse(output)
    world = tree.getroot().find("world")
    rng = random.Random(seed)
    # Replace the dense random checker walls with fewer distinct visual cues.
    for model in world.findall("model"):
        if not model.get("name", "").startswith("mission_wall_"):
            continue
        link = model.find("link")
        for visual in list(link.findall("visual")):
            if visual.get("name", "").startswith("panel_"):
                link.remove(visual)
        length = float(link.findtext("collision/geometry/box/size").split()[0])
        decorate_wall(link, length, rng)

    for i, (x, length) in enumerate(PARTITION_SEGMENTS):
        link = physical_box(world, f"indoor_partition_{i}", x, 1.6, 0.8,
                            length, 0.12, 1.6, "0.76 0.79 0.78 1")
        decorate_wall(link, length, rng)
    # Cabinets and utility stations outside the nominal route and door openings.
    for name, x, y, length, width, height in (
        ("workbench", -0.65, -1.35, 1.25, 0.55, 0.75),
        ("storage_a", 3.55, -1.40, 1.30, 0.55, 1.15),
        ("storage_b", 6.85, 0.15, 0.55, 0.95, 1.20),
        ("utility_a", -1.15, 3.70, 0.65, 1.05, 0.95),
        ("utility_b", 6.65, 4.30, 1.20, 0.55, 0.85),
        ("storage_c", 3.15, 4.60, 1.35, 0.45, 1.15),
    ):
        link = physical_box(world, name, x, y, height / 2, length, width, height,
                            "0.28 0.36 0.40 1")
        # Local geometry gives additional near-field features without changing collision size.
        for i in range(3):
            for face in (-1, 1):
                visual_box(link, f"drawer_{face}_{i}",
                           f"0 {face * (width / 2 + 0.002)} {(i - 1) * height / 4} 0 0 0",
                           f"{length * 0.8} 0.003 {height * 0.12}", rng.choice(WALL_COLORS))
    # Keep the existing moving obstacle in the lower room so its path does not hit a partition.
    obstacle = world.find("model[@name='crossing_obstacle']")
    joint = obstacle.find("joint[@name='slide']/axis/limit")
    # Center and limit travel so the physical block clears surrounding walls.
    obstacle.find("pose").text = "2.3 0.65 0.4 0 0 0"
    # Moving obstacle stays below y=1.6 partition, including half-width.
    joint.find("upper").text = "0.55"
    # Target mapping is bounded by the joint. Lower target -2 -> -1.35, in free space.
    joint.find("lower").text = "-2.0"
    # Floor paint is visual only, outside the collision hierarchy.
    floor = world.find("model[@name='floor']/link")
    for number, (x, y) in enumerate(((1, 1.6), (4.8, 1.6))):
        visual_box(floor, f"door_threshold_{number}",
                   f"{x} {y} 0.002 0 0 0", "1.5 0.22 0.004", "0.87 0.65 0.17 1")
    ET.indent(tree, space="  ")
    tree.write(output, encoding="utf-8", xml_declaration=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--base", type=Path, default=Path("assets/simulation/shield_lab_robot.sdf"))
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--seed", type=int, default=1729)
    args = p.parse_args()
    build(args.base, args.output, args.seed)
