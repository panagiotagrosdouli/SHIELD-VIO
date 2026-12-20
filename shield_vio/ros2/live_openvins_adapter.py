"""Expose actual OpenVINS corrected filter odometry; no truth or fallback estimator."""
import argparse
from collections import Counter
import json
import math
from pathlib import Path

import numpy as np


def yaw_from_quaternion(quat):
    x, y, z, w = quat
    return math.atan2(2*(w*z+x*y), 1-2*(y*y+z*z))


def quaternion_from_yaw(yaw):
    return [0., 0., math.sin(yaw/2), math.cos(yaw/2)]


def planar_alignment(previous_pose, fresh_pose):
    """Return the fixed SE(2) transform that joins a held restart epoch."""
    from shield_vio.ros2.recovery_contract import compose, inverse
    if any(len(p) != 3 or not all(math.isfinite(x) for x in p)
           for p in (previous_pose, fresh_pose)):
        raise ValueError("invalid planar continuity pose")
    return compose(previous_pose, inverse(fresh_pose))


def apply_planar_alignment(alignment, pose):
    from shield_vio.ros2.recovery_contract import compose
    return compose(alignment, pose)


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
    parser.add_argument("--continuity-file", type=Path,
                        help="causal last-pose receipt shared across a held restart")
    args = parser.parse_args()
    rclpy.init()
    node = rclpy.create_node("shield_live_openvins_adapter")
    pub = node.create_publisher(Odometry, "/mission/odom", 20)
    tf = TransformBroadcaster(node)
    last = -1
    previous = None
    counts = Counter()
    alignment = None
    previous_receipt = None
    if args.continuity_file and args.continuity_file.is_file():
        try:
            previous_receipt = json.loads(args.continuity_file.read_text())
            previous_pose = tuple(previous_receipt["pose"])
            if len(previous_pose) != 3 or not all(math.isfinite(x) for x in previous_pose):
                raise ValueError("invalid continuity receipt")
            counts["continuity_receipt_loaded"] += 1
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError):
            counts["continuity_receipt_rejected"] += 1
            previous_receipt = None

    def report():
        payload = dict(counts)
        payload["source"] = "/ov_msckf/shield_fused_odom"
        payload["last_accepted_stamp_ns"] = last
        payload["truth_used"] = False
        if args.output:
            temporary = args.output.with_suffix(".tmp")
            temporary.write_text(json.dumps(payload, indent=2)+"\n")
            temporary.replace(args.output)
        return payload

    def receive(msg):
        nonlocal last, previous, alignment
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
        raw_pose = (p.x, p.y, yaw_from_quaternion(quat))
        if alignment is None and previous_receipt is not None:
            try:
                alignment = planar_alignment(previous_receipt["pose"], raw_pose)
                counts["continuity_applied"] += 1
            except (ValueError, KeyError, TypeError):
                counts["continuity_failed"] += 1
                return
        if alignment is not None:
            aligned = apply_planar_alignment(alignment, raw_pose)
            p.x, p.y = aligned[:2]
            qx, qy, qz, qw = quaternion_from_yaw(aligned[2])
            q.x, q.y, q.z, q.w = qx, qy, qz, qw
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
        if args.continuity_file:
            receipt = {"pose": [p.x, p.y, yaw_from_quaternion([q.x, q.y, q.z, q.w])],
                       "stamp_ns": stamp, "truth_used": False}
            temporary = args.continuity_file.with_suffix(".tmp")
            args.continuity_file.parent.mkdir(parents=True, exist_ok=True)
            temporary.write_text(json.dumps(receipt, indent=2)+"\n")
            temporary.replace(args.continuity_file)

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
