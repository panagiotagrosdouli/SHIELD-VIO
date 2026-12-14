"""Extend the stationary sensor bench with model-pose truth and visual texture."""
from __future__ import annotations

import argparse
import xml.etree.ElementTree as ET
from pathlib import Path

from scripts.build_gazebo_sensor_world import add_world_sensors


def build(base, output):
    add_world_sensors(base, output)
    tree = ET.parse(output)
    world = tree.getroot().find("world")
    robot = world.find("model[@name='shield_lab_robot']")
    robot.append(ET.fromstring("""
    <plugin filename="gz-sim-pose-publisher-system" name="gz::sim::systems::PosePublisher">
      <publish_link_pose>false</publish_link_pose>
      <publish_sensor_pose>false</publish_sensor_pose>
      <publish_visual_pose>false</publish_visual_pose>
      <publish_collision_pose>false</publish_collision_pose>
      <publish_nested_model_pose>false</publish_nested_model_pose>
      <publish_model_pose>true</publish_model_pose>
      <use_pose_vector_msg>true</use_pose_vector_msg>
      <update_frequency>50</update_frequency>
    </plugin>"""))
    for model in world.findall("model"):
        if not model.attrib["name"].startswith("landmark_"):
            continue
        link = model.find("link")
        a, b, c = map(float, link.findtext("visual/geometry/box/size").split())
        for i in range(4):
            for j in range(6):
                color = "0.94 0.94 0.94 1" if (i + j) % 2 else "0.03 0.03 0.03 1"
                y = (i - 1.5) * b / 4
                z = (j - 2.5) * c / 6
                link.append(ET.fromstring(f"""
                <visual name="texture_{i}_{j}">
                  <pose>{-a / 2 - 0.002} {y} {z} 0 0 0</pose>
                  <geometry><box><size>0.003 {b / 4 * .95} {c / 6 * .95}</size></box></geometry>
                  <material><ambient>{color}</ambient><diffuse>{color}</diffuse></material>
                </visual>"""))
    ET.indent(tree, space="  ")
    tree.write(output, encoding="utf-8", xml_declaration=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--base", type=Path, default=Path("assets/simulation/shield_lab_robot.sdf"))
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    build(args.base, args.output)
