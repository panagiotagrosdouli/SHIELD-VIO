"""Deliver matched simulator-time faults to live VIO and SLAM sensor topics."""
import argparse
import copy
import csv
from pathlib import Path

from shield_vio.ros2.simulation_profiles import (
    FAULT_PROFILES, OBSTACLE_MODES, SCENES, scheduled_fault, obstacle_position_target,
)
from shield_vio.ros2.interactive_policy import ManualFault


def main():
    import rclpy
    from rclpy.qos import qos_profile_sensor_data
    from sensor_msgs.msg import CameraInfo, Image, Imu, LaserScan
    from std_msgs.msg import Float64, UInt64, String
    from geometry_msgs.msg import TransformStamped
    from tf2_ros.static_transform_broadcaster import StaticTransformBroadcaster

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--condition", choices=("clean", "fault", "manual"), required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--scene", choices=SCENES, default="lab")
    p.add_argument("--fault-profile", choices=FAULT_PROFILES, default="combined")
    p.add_argument("--obstacle", choices=OBSTACLE_MODES, default="moving")
    args = p.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    log = args.output.open("w", newline="")
    writer = csv.writer(log)
    writer.writerow(["stamp_ns", "stream", "applied_fault", "source_value", "published_value"])
    rclpy.init()
    node = rclpy.create_node("mission_fault_relay")
    start = None
    target = None
    manual = ManualFault()
    newest = -1
    fault_status = node.create_publisher(String, "/mission/fault_state", 10)

    def request(msg):
        if args.condition == "manual" and start is not None and newest >= start:
            manual.request(msg.data, newest)

    node.create_subscription(String, "/mission/manual_fault", request, 10)
    obstacle = node.create_publisher(Float64, "/shield_lab/obstacle_target", 10)
    tf = StaticTransformBroadcaster(node)
    transform = TransformStamped()
    transform.header.frame_id, transform.child_frame_id = "base_link", "mission_lidar"
    transform.transform.translation.x, transform.transform.translation.z = .15, .19
    transform.transform.rotation.w = 1.
    tf.sendTransform(transform)

    def set_start(msg):
        nonlocal start
        if start is None:
            start = msg.data

    def phase(msg):
        stamp = msg.header.stamp.sec * 10**9 + msg.header.stamp.nanosec
        elapsed = (stamp - start) / 1e9 if start is not None else -1
        nonlocal newest
        newest = max(newest, stamp)
        fault = scheduled_fault(elapsed, args.fault_profile) if args.condition == "fault" else "none"
        if args.condition == "manual":
            fault = manual.active(stamp)
        return stamp, elapsed, fault

    for side in ("left", "right"):
        image_pub = node.create_publisher(Image, f"/mission/{side}/image_rect", 10)
        info_pub = node.create_publisher(CameraInfo, f"/mission/{side}/camera_info", 10)

        def image(msg, pub=image_pub, name=side):
            stamp, _, fault = phase(msg)
            before = after = ""
            if fault == "camera_blackout":
                before = sum(bool(x) for x in msg.data)
                msg = copy.deepcopy(msg)
                msg.data = bytes(len(msg.data))
                after = sum(bool(x) for x in msg.data)
            pub.publish(msg)
            writer.writerow([stamp, name, fault if fault == "camera_blackout" else "none", before, after])

        node.create_subscription(Image, f"/stereo/{side}/image_rect", image, 10)
        node.create_subscription(CameraInfo, f"/stereo/{side}/camera_info",
                                 lambda m, pub=info_pub: pub.publish(m), 10)
    imu_pub = node.create_publisher(Imu, "/mission/imu", 50)
    scan_pub = node.create_publisher(LaserScan, "/mission/scan", 10)

    def imu(msg):
        nonlocal target
        stamp, elapsed, fault = phase(msg)
        before = msg.angular_velocity.z
        if fault == "gyro_bias":
            msg = copy.deepcopy(msg)
            msg.angular_velocity.z += .12
        imu_pub.publish(msg)
        if stamp % 100_000_000 < 5_000_000:
            fault_status.publish(String(data=fault))
        writer.writerow([stamp, "imu", fault if fault == "gyro_bias" else "none", before, msg.angular_velocity.z])
        if start is not None:
            desired = obstacle_position_target(elapsed, args.obstacle, args.scene)
            if desired != target:
                target = desired
                obstacle.publish(Float64(data=desired))

    def scan(msg):
        msg.header.frame_id = "mission_lidar"
        scan_pub.publish(msg)

    node.create_subscription(UInt64, "/mission/start_ns", set_start, 10)
    node.create_subscription(Imu, "/shield_lab/imu", imu, qos_profile_sensor_data)
    node.create_subscription(LaserScan, "/shield_lab/scan", scan, qos_profile_sensor_data)
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        log.close()
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == "__main__":
    main()

