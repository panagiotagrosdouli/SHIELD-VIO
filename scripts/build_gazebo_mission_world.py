"""Larger deterministic Gazebo lab with a physical moving obstacle and lidar."""
import argparse
import random
import xml.etree.ElementTree as ET
from pathlib import Path

from scripts.build_gazebo_stable_world import stable_world


def build(base, output, seed=1729):
    stable_world(base, output)
    tree = ET.parse(output)
    world = tree.getroot().find("world")
    robot = world.find("model[@name='shield_lab_robot']")
    link = robot.find("link[@name='base']")
    for model in list(world.findall("model")):
        if model.get("name", "").startswith("landmark_"):
            world.remove(model)
    for size in world.findall("model[@name='floor']/link/*/geometry/plane/size"):
        size.text = "20 20"
    link.append(ET.fromstring("""
    <sensor name="navigation_lidar" type="gpu_lidar">
      <pose>0.15 0 0.19 0 0 0</pose><topic>/shield_lab/scan</topic>
      <always_on>true</always_on><update_rate>10</update_rate>
      <lidar><scan><horizontal><samples>360</samples><resolution>1</resolution>
      <min_angle>-3.14159265</min_angle><max_angle>3.14159265</max_angle>
      </horizontal></scan><range><min>0.08</min><max>12</max><resolution>0.01</resolution></range></lidar>
    </sensor>"""))
    rng = random.Random(seed)
    for index, (x, y, yaw) in enumerate(((3, -2, 0), (3, 5, 0), (-2, 1.5, 1.57079632679),
                                          (8, 1.5, 1.57079632679))):
        length = 10 if index < 2 else 7
        wall = ET.fromstring(f"""
        <model name="mission_wall_{index}"><static>true</static><pose>{x} {y} 0.8 0 0 {yaw}</pose>
        <link name="wall"><collision name="collision"><geometry><box><size>{length} 0.12 1.6</size></box></geometry></collision>
        <visual name="wall"><geometry><box><size>{length} 0.12 1.6</size></box></geometry>
        <material><ambient>0.7 0.7 0.7 1</ambient><diffuse>0.7 0.7 0.7 1</diffuse></material></visual></link></model>""")
        face = wall.find("link")
        for i in range(int(length * 5)):
            for j in range(7):
                xx = -length / 2 + 0.1 + i * .2 + rng.uniform(-.025, .025)
                zz = -.65 + j * .2
                color = rng.choice(("0.05 0.05 0.05 1", "0.9 0.9 0.9 1",
                                    "0.1 0.3 0.7 1", "0.7 0.2 0.1 1"))
                for sign in (-1, 1):
                    face.append(ET.fromstring(f"""
                    <visual name="panel_{i}_{j}_{sign}"><pose>{xx} {sign * .062} {zz} 0 0 0</pose>
                    <geometry><box><size>{rng.uniform(.06,.17)} .003 {rng.uniform(.07,.17)}</size></box></geometry>
                    <material><ambient>{color}</ambient><diffuse>{color}</diffuse></material></visual>"""))
        world.append(wall)
    # Collision geometry moves along a constrained prismatic joint, not an image overlay.
    # Keep the moving block outside the lab route's x corridor.  Its y motion still
    # exercises the real Gazebo joint, LiDAR and pose-evidence path without making
    # the default route intentionally drive into a collision envelope.  This is a
    # scene-design constraint, not a bypass of the independent LiDAR stop.
    world.append(ET.fromstring("""
    <model name="crossing_obstacle"><pose>2.8 2 0.4 0 0 0</pose>
      <link name="anchor"><inertial><mass>1</mass><inertia><ixx>1</ixx><iyy>1</iyy><izz>1</izz></inertia></inertial></link>
      <joint name="anchor_world" type="fixed"><parent>world</parent><child>anchor</child></joint>
      <link name="block"><inertial><mass>2</mass><inertia><ixx>0.1</ixx><iyy>0.1</iyy><izz>0.1</izz></inertia></inertial>
        <collision name="collision"><geometry><box><size>.5 .5 .8</size></box></geometry></collision>
        <visual name="visual"><geometry><box><size>.5 .5 .8</size></box></geometry>
        <material><ambient>0.85 0.2 0.1 1</ambient><diffuse>0.85 0.2 0.1 1</diffuse></material></visual>
      </link>
      <joint name="slide" type="prismatic"><parent>anchor</parent><child>block</child>
        <axis><xyz>0 1 0</xyz><limit><lower>-2.2</lower><upper>1.5</upper><effort>30</effort><velocity>0.3</velocity></limit></axis>
      </joint>
      <plugin filename="gz-sim-pose-publisher-system" name="gz::sim::systems::PosePublisher">
        <publish_link_pose>true</publish_link_pose><publish_sensor_pose>false</publish_sensor_pose>
        <publish_visual_pose>false</publish_visual_pose><publish_collision_pose>false</publish_collision_pose>
        <publish_model_pose>false</publish_model_pose><publish_nested_model_pose>false</publish_nested_model_pose>
        <use_pose_vector_msg>true</use_pose_vector_msg><update_frequency>20</update_frequency>
      </plugin>
      <plugin filename="gz-sim-joint-position-controller-system" name="gz::sim::systems::JointPositionController">
        <joint_name>slide</joint_name><topic>/shield_lab/obstacle_target</topic><p_gain>8</p_gain><i_gain>0</i_gain><d_gain>1</d_gain><cmd_max>15</cmd_max><cmd_min>-15</cmd_min>
      </plugin>
    </model>"""))
    ET.indent(tree, space="  ")
    tree.write(output, encoding="utf-8", xml_declaration=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--base", type=Path, default=Path("assets/simulation/shield_lab_robot.sdf"))
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--seed", type=int, default=1729, help="appearance seed, not physics seed")
    a = p.parse_args()
    build(a.base, a.output, seed=a.seed)
