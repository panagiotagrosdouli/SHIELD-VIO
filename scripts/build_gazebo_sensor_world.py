"""Derive a deterministic stereo/IMU bench from the generic wheeled robot SDF."""
from __future__ import annotations

import argparse
import xml.etree.ElementTree as ET
from pathlib import Path


def add_world_sensors(base, output):
    tree = ET.parse(base)
    world = tree.getroot().find("world")
    robot = world.find("model[@name='shield_lab_robot']")
    link = robot.find("link[@name='base']")
    if any(link.findall("sensor")):
        raise ValueError("base must be uninstrumented")
    world.append(ET.fromstring(
        '<plugin filename="gz-sim-sensors-system" name="gz::sim::systems::Sensors">'
        '<render_engine>ogre2</render_engine></plugin>'))
    world.append(ET.fromstring(
        '<plugin filename="gz-sim-imu-system" name="gz::sim::systems::Imu"/>'))
    for side, lateral in (("left", 0.06), ("right", -0.06)):
        link.append(ET.fromstring(f"""
        <sensor name="{side}_camera" type="camera">
          <pose>0.18 {lateral} 0.12 0 0 0</pose>
          <always_on>true</always_on><update_rate>20</update_rate>
          <topic>/shield_lab/{side}/image</topic>
          <camera>
            <camera_info_topic>/shield_lab/{side}/camera_info</camera_info_topic>
            <horizontal_fov>1.3962634016</horizontal_fov>
            <image><width>320</width><height>240</height><format>R8G8B8</format></image>
            <clip><near>0.05</near><far>15</far></clip>
          </camera>
        </sensor>"""))
    link.append(ET.fromstring("""
    <sensor name="imu" type="imu">
      <always_on>true</always_on><update_rate>200</update_rate><topic>/shield_lab/imu</topic>
      <imu/>
    </sensor>"""))
    # Self-contained geometry, no online Fuel asset required.
    landmarks = (
        (1.4, -0.60, 0.38, 0.28, 0.35, 0.76, "0.8 0.17 0.08 1"),
        (1.8, 0.54, 0.30, 0.32, 0.35, 0.60, "0.1 0.6 0.24 1"),
        (2.5, 0.0, 0.50, 0.28, 0.5, 1.0, "0.1 0.25 0.85 1"),
        (3.4, -1.0, 0.42, 0.5, 0.3, 0.84, "0.8 0.7 0.1 1"),
        (3.7, 0.9, 0.60, 0.4, 0.4, 1.2, "0.7 0.2 0.7 1"),
    )
    for i, (x, y, z, a, b, c, color) in enumerate(landmarks):
        world.append(ET.fromstring(f"""
        <model name="landmark_{i}"><static>true</static><pose>{x} {y} {z} 0 0 0</pose>
          <link name="body">
            <collision name="collision"><geometry><box><size>{a} {b} {c}</size></box></geometry></collision>
            <visual name="visual"><geometry><box><size>{a} {b} {c}</size></box></geometry>
              <material><ambient>{color}</ambient><diffuse>{color}</diffuse></material></visual>
          </link>
        </model>"""))
    output.parent.mkdir(parents=True, exist_ok=True)
    ET.indent(tree, space="  ")
    tree.write(output, encoding="utf-8", xml_declaration=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path, default=Path("assets/simulation/shield_lab_robot.sdf"))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    add_world_sensors(args.base, args.output)
