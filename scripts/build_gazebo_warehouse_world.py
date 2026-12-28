"""Warehouse development scene using the existing physical mission robot."""
import argparse
import xml.etree.ElementTree as ET
from pathlib import Path

from scripts.build_gazebo_mission_world import build as build_mission


def build(base, output, seed=1729):
    build_mission(base, output, seed=seed)
    tree = ET.parse(output)
    world = tree.getroot().find("world")
    # Keep the existing route corridor clear; racks occupy the far side.
    for index, (x, y) in enumerate(((1., 4.), (3., 4.), (5., 4.), (7., 4.))):
        model = ET.SubElement(world, "model", name=f"warehouse_rack_{index}")
        ET.SubElement(model, "static").text = "true"
        ET.SubElement(model, "pose").text = f"{x} {y} 0 0 0 0"
        link = ET.SubElement(model, "link", name="rack")
        for part, pose, size in [
            ("left", "-.65 0 .8 0 0 0", ".08 .55 1.6"),
            ("right", ".65 0 .8 0 0 0", ".08 .55 1.6"),
            *[(f"shelf_{i}", f"0 0 {z} 0 0 0", "1.4 .55 .06")
              for i, z in enumerate((.15, .65, 1.15, 1.55))],
        ]:
            for tag in ("collision", "visual"):
                item = ET.SubElement(link, tag, name=f"{part}_{tag}")
                ET.SubElement(item, "pose").text = pose
                box = ET.SubElement(ET.SubElement(item, "geometry"), "box")
                ET.SubElement(box, "size").text = size
                if tag == "visual":
                    material = ET.SubElement(item, "material")
                    ET.SubElement(material, "diffuse").text = ".25 .35 .55 1"
    ET.indent(tree, space="  ")
    tree.write(output, encoding="utf-8", xml_declaration=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path, default=Path("assets/simulation/shield_lab_robot.sdf"))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=1729)
    args = parser.parse_args()
    build(args.base, args.output, args.seed)
