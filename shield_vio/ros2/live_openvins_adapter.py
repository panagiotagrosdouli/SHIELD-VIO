"""Expose actual OpenVINS corrected filter odometry; no truth or fallback estimator."""
import argparse
from collections import Counter
import json
import math
from pathlib import Path

import numpy as np


def angular_velocity(previous, current, dt):
    """Causal body-frame rotation increment from consecutive corrected poses."""
    if not 0 < dt <= .5:
        return np.zeros(3)
    a, b = np.asarray(previous), np.asarray(current)
    av, aw = -a[:3], a[3]
    bv, bw = b[:3], b[3]
    v = aw*bv + bw*av + np.cross(av, bv)
    w = aw*bw - np.dot(av,bv)
    if w < 0:
        v, w = -v, -w
    n = np.linalg.norm(v)
    return v * (2*math.atan2(n,w)/(n*dt)) if n > 1e-10 else 2*v/dt


def main():
    import rclpy
    from rclpy.executors import ExternalShutdownException
    from rclpy.qos import qos_profile_sensor_data
    from geometry_msgs.msg import TransformStamped, PoseWithCovarianceStamped
    from nav_msgs.msg import Odometry
    from tf2_ros import TransformBroadcaster

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    rclpy.init()
    node = rclpy.create_node("shield_live_openvins_adapter")
    pub = node.create_publisher(Odometry, "/mission/odom", 20)
    tf = TransformBroadcaster(node)
    last = -1
    previous = None
    counts = Counter({key: 0 for key in (
        "corrected_received", "propagated_received", "pose_received", "accepted",
        "rejected_frame", "rejected_stamp", "rejected_nonfinite_or_rotation",
        "rejected_covariance",
    )})

    def report():
        payload = dict(counts)
        payload["source"] = "/ov_msckf/shield_fused_odom"
        payload["last_accepted_stamp_ns"] = last
        payload["truth_used"] = False
        payload["publisher_counts"] = {
            topic: node.count_publishers(topic) for topic in (
                "/ov_msckf/shield_fused_odom", "/ov_msckf/odomimu", "/ov_msckf/poseimu"
            )
        }
        if args.output:
            temporary = args.output.with_suffix(".tmp")
            temporary.write_text(json.dumps(payload, indent=2)+"\n")
            temporary.replace(args.output)
        return payload

    def receive(msg):
        nonlocal last, previous
        counts["corrected_received"] += 1
        p, q = msg.pose.pose.position, msg.pose.pose.orientation
        stamp = msg.header.stamp.sec * 10**9 + msg.header.stamp.nanosec
        quat = [q.x,q.y,q.z,q.w]
        vals = [p.x,p.y,p.z,*quat,*msg.pose.covariance,*msg.twist.covariance]
        v = msg.twist.twist.linear
        vals += [v.x,v.y,v.z]
        if msg.header.frame_id != "global" or msg.child_frame_id != "imu":
            counts["rejected_frame"] += 1
            return
        if stamp <= last:
            counts["rejected_stamp"] += 1
            return
        if not all(math.isfinite(x) for x in vals) or abs(np.linalg.norm(quat)-1)>1e-3:
            counts["rejected_nonfinite_or_rotation"] += 1
            return
        if any(msg.pose.covariance[i*6+i]<0 for i in range(6)):
            counts["rejected_covariance"] += 1
            return
        if previous is not None:
            w = angular_velocity(previous,quat,(stamp-last)/1e9)
            msg.twist.twist.angular.x, msg.twist.twist.angular.y, msg.twist.twist.angular.z = map(float,w)
        last, previous = stamp, quat
        msg.header.frame_id, msg.child_frame_id = "odom", "base_link"
        transform = TransformStamped()
        transform.header, transform.child_frame_id = msg.header, msg.child_frame_id
        transform.transform.translation.x = p.x
        transform.transform.translation.y = p.y
        transform.transform.translation.z = p.z
        transform.transform.rotation = q
        tf.sendTransform(transform)
        pub.publish(msg)
        counts["accepted"] += 1

    def count(key):
        def callback(_):
            counts[key] += 1
        return callback

    node.create_subscription(Odometry, "/ov_msckf/shield_fused_odom", receive, qos_profile_sensor_data)
    node.create_subscription(Odometry, "/ov_msckf/odomimu", count("propagated_received"), qos_profile_sensor_data)
    node.create_subscription(PoseWithCovarianceStamped, "/ov_msckf/poseimu",
                             count("pose_received"), qos_profile_sensor_data)
    node.create_timer(2., report)
    try:
        rclpy.spin(node)
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        print(json.dumps(report(),indent=2),flush=True)
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == "__main__":
    main()
