"""Read-only RTAB-Map localization evidence; no command or TF publisher."""
import argparse
import csv
import math
import time
from pathlib import Path


def main():
    import rclpy
    from rclpy.qos import qos_profile_sensor_data
    from geometry_msgs.msg import PoseWithCovarianceStamped
    from rtabmap_msgs.msg import Info

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--duration", type=float, default=70.)
    a = p.parse_args()
    if not math.isfinite(a.duration) or a.duration <= 0:
        p.error("duration must be positive and finite")
    a.output.mkdir(parents=True, exist_ok=True)
    rclpy.init()
    node = rclpy.create_node("relocalization_evidence")

    def stamp(m):
        return m.header.stamp.sec*10**9 + m.header.stamp.nanosec

    with (a.output/"events.csv").open("w", newline="") as eh, (a.output/"poses.csv").open("w", newline="") as ph:
        events, poses = csv.writer(eh), csv.writer(ph)
        events.writerow(["timestamp_ns", "ref_id", "loop_closure_id", "proximity_id"])
        poses.writerow(["timestamp_ns", "x", "y", "z", "qx", "qy", "qz", "qw", "frame_id"])
        last = -1

        def info(m):
            events.writerow([stamp(m), m.ref_id, m.loop_closure_id, m.proximity_detection_id])
            eh.flush()

        def pose(m):
            nonlocal last
            t = stamp(m)
            if t <= last:
                return
            x, q = m.pose.pose.position, m.pose.pose.orientation
            poses.writerow([t, x.x, x.y, x.z, q.x, q.y, q.z, q.w, m.header.frame_id])
            ph.flush()
            last = t

        node.create_subscription(Info, "/shield_slam/info", info, qos_profile_sensor_data)
        node.create_subscription(PoseWithCovarianceStamped, "/shield_slam/localization_pose", pose, qos_profile_sensor_data)
        try:
            end = time.monotonic() + a.duration
            while rclpy.ok() and time.monotonic() < end:
                rclpy.spin_once(node, timeout_sec=.1)
        finally:
            node.destroy_node()
            rclpy.try_shutdown()


if __name__ == "__main__":
    main()
