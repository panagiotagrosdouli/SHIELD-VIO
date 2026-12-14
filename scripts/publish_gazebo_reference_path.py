"""ROS 2 read-only publisher for an archived, measured Gazebo reference trajectory."""
import argparse
import json
from pathlib import Path

from shield_vio.ros2.reference_path import load_reference, path_message


def main():
    import rclpy
    from nav_msgs.msg import Path as PathMsg
    from rclpy.qos import DurabilityPolicy, QoSProfile, ReliabilityPolicy

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--capture", required=True, type=Path)
    args = p.parse_args()
    poses, distance = load_reference(args.capture)
    rclpy.init()
    node = rclpy.create_node("shield_gazebo_reference_visualization")
    qos = QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL,
                     reliability=ReliabilityPolicy.RELIABLE)
    pub = node.create_publisher(PathMsg, "/shield_vio/evaluation/reference_path", qos)
    msg = path_message(poses)
    pub.publish(msg)
    node.create_timer(1.0, lambda: pub.publish(msg))
    print(json.dumps({"poses": len(poses), "path_length_m": distance,
                      "source": "archived Gazebo model pose", "hardware": False,
                      "estimated_path": False, "commands_published": False}), flush=True)
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == "__main__":
    main()
