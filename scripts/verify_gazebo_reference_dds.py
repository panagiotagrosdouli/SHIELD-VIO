"""Verify every pose received over ROS2 DDS against the original reference."""
import argparse
import json
import time
from pathlib import Path

from shield_vio.ros2.reference_path import load_reference


def main():
    import rclpy
    from nav_msgs.msg import Path as PathMsg
    from rclpy.qos import DurabilityPolicy, QoSProfile, ReliabilityPolicy

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--capture", required=True, type=Path)
    args = p.parse_args()
    poses, distance = load_reference(args.capture)
    rclpy.init()
    node = rclpy.create_node("shield_reference_dds_audit")
    received = []
    qos = QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL,
                     reliability=ReliabilityPolicy.RELIABLE)
    node.create_subscription(PathMsg, "/shield_vio/evaluation/reference_path", received.append, qos)
    try:
        deadline = time.monotonic() + 15
        while not received and time.monotonic() < deadline:
            rclpy.spin_once(node, timeout_sec=0.1)
        if not received:
            raise ValueError("no reference path received")
        msg = received[-1]
        assert msg.header.frame_id == "gazebo_world"
        assert len(msg.poses) == len(poses)
        for actual, (t, expected) in zip(msg.poses, poses, strict=True):
            assert actual.header.frame_id == "gazebo_world"
            assert actual.header.stamp.sec * 1_000_000_000 + actual.header.stamp.nanosec == t
            p, q = actual.pose.position, actual.pose.orientation
            assert (p.x, p.y, p.z, q.w, q.x, q.y, q.z) == expected
        print(json.dumps({"dds_exact": True, "poses": len(poses), "path_length_m": distance,
                          "rviz_gui_tested": False, "hardware": False}), flush=True)
    finally:
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == "__main__":
    main()
