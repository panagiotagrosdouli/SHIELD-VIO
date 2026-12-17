"""Live ROS2/Gazebo closed-loop development mission; no physical hardware or VIO."""
from __future__ import annotations

import argparse
import csv
import json
import math
import time
from pathlib import Path

import numpy as np
from PIL import Image as PILImage

from shield_vio.ros2.live_sensor_health import blackout, sensor_health
from shield_vio.ros2.sensor_capture import decode_image

CASES = ("clean_shield", "blackout_bypass", "blackout_shield")
TARGET_M = .85
DURATION_NS = 12_000_000_000


def stamp(msg):
    return msg.header.stamp.sec * 1_000_000_000 + msg.header.stamp.nanosec


def main():
    import rclpy
    from geometry_msgs.msg import Twist, TwistStamped
    from nav_msgs.msg import Odometry
    from rclpy.qos import qos_profile_sensor_data
    from sensor_msgs.msg import Image, Imu
    from std_msgs.msg import String
    from std_srvs.srv import Trigger
    from tf2_msgs.msg import TFMessage

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--case", choices=CASES, required=True)
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    out = args.output
    out.mkdir(parents=True, exist_ok=True)
    enabled = args.case != "blackout_bypass"
    inject = args.case != "clean_shield"
    rclpy.init()
    node = rclpy.create_node("shield_live_gazebo_mission")
    command = node.create_publisher(TwistStamped, "/shield_vio/cmd_vel_in", 1)
    health = node.create_publisher(String, "/shield_vio/health", 1)
    motor = node.create_publisher(Twist, "/shield_lab/gz_cmd_vel", 1)
    arm = node.create_client(Trigger, "/shield_vio/arm")
    images = {"left": {}, "right": {}}
    last_images = {"left": -1, "right": -1}
    imu = odom = gate = None
    state = "UNKNOWN"
    truth, trace, health_trace = [], [], []
    origin = odom_origin = None
    last_pair = -1
    last_tick = 0.
    armed = not enabled
    arm_future = None
    snapshots = set()
    invalid = []

    def camera(msg, side):
        t = stamp(msg)
        if t <= last_images[side]:
            invalid.append("non-increasing image timestamp")
            return
        last_images[side] = t
        try:
            a = decode_image(msg.data, msg.width, msg.height, msg.step, msg.encoding)
            if a.shape[:2] != (240, 320):
                raise ValueError("unexpected image shape")
            images[side][t] = (time.monotonic(), a)
            while len(images[side]) > 12:
                del images[side][next(iter(images[side]))]
        except ValueError as exc:
            invalid.append(str(exc))

    def inertial(msg):
        nonlocal imu
        t = stamp(msg)
        a = msg.linear_acceleration
        v = (a.x, a.y, a.z)
        if not np.isfinite(v).all() or (imu is not None and t <= imu[0]):
            invalid.append("invalid IMU timestamp or values")
            return
        imu = (t, time.monotonic(), v)

    def wheel(msg):
        nonlocal odom
        p, q = msg.pose.pose.position, msg.pose.pose.orientation
        yaw = math.atan2(2*(q.w*q.z+q.x*q.y), 1-2*(q.y*q.y+q.z*q.z))
        v = msg.twist.twist.linear.x
        if not np.isfinite([p.x, p.y, yaw, v]).all():
            invalid.append("invalid wheel odometry")
            return
        odom = (time.monotonic(), p.x, p.y, yaw, v)

    def gate_output(msg):
        nonlocal gate
        gate = (time.monotonic(), msg.twist.linear.x, msg.twist.angular.z)

    def status(msg):
        nonlocal state
        state = msg.data

    def reference(msg):
        # Evaluation only; never consulted for readiness, arming, health or control.
        for tr in msg.transforms:
            if tr.child_frame_id == "shield_lab_robot" and tr.header.frame_id in ("shield_lab", "world"):
                t, p = stamp(tr), tr.transform.translation
                if np.isfinite([p.x,p.y,p.z]).all() and (not truth or t > truth[-1][0]):
                    truth.append((t, p.x, p.y, p.z))

    for side in images:
        node.create_subscription(Image, f"/shield_lab/{side}/image",
                                 lambda m,s=side: camera(m,s), qos_profile_sensor_data)
    node.create_subscription(Imu, "/shield_lab/imu", inertial, qos_profile_sensor_data)
    node.create_subscription(Odometry, "/shield_lab/odom", wheel, 10)
    node.create_subscription(TFMessage, "/model/shield_lab_robot/pose", reference, qos_profile_sensor_data)
    node.create_subscription(TwistStamped, "/shield_vio/sim_cmd_vel", gate_output, 1)
    node.create_subscription(String, "/shield_vio/gate_state", status, 1)

    def send(v,w):
        msg = Twist()
        msg.linear.x, msg.angular.z = float(v), float(w)
        motor.publish(msg)

    def write_rows(name, header, rows):
        with (out/name).open("w", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(header)
            writer.writerows(rows)

    latest_health = None
    completed = False
    try:
        if enabled and not arm.wait_for_service(timeout_sec=30):
            raise ValueError("gate arm service unavailable")
        deadline = time.monotonic()+120
        while time.monotonic() < deadline:
            rclpy.spin_once(node, timeout_sec=.005)
            if invalid:
                raise ValueError(invalid[0])
            now = time.monotonic()
            common = sorted(t for t in images["left"].keys() & images["right"].keys() if t > last_pair)
            # Do not publish a fresh health envelope from stale or future source-time IMU.
            # Latest IMU must be close to the camera pair, wall-time fresh.
            if common and imu is not None and odom is not None:
                t = common[-1]
                l, rr = images["left"][t], images["right"][t]
                if (now-min(l[0],rr[0],imu[1]) <= .20 and abs(imu[0]-t) <= 100_000_000
                        and now-odom[0] <= .20):
                    if origin is None:
                        origin, odom_origin = t, odom[1:4]
                    rel = t-origin
                    a,b = blackout(l[1],rel,inject), blackout(rr[1],rel,inject)
                    risk, visual, inertial_q, contrast = sensor_health(a,b,imu[2])
                    latest_health = (now,risk,visual,inertial_q)
                    # Zero covariance is an explicit unused placeholder for this non-estimator smoke.
                    health.publish(String(data=json.dumps({"stamp_ns":node.get_clock().now().nanoseconds,
                        "risk":risk,"covariance_trace":0.0,"visual_quality":visual,"imu_health":inertial_q})))
                    health_trace.append([t,rel,risk,visual,inertial_q,*contrast,imu[0]])
                    last_pair = t
                    for name, when in (("normal",3_000_000_000),("fault_window",5_000_000_000),("after",8_000_000_000)):
                        if rel >= when and name not in snapshots:
                            PILImage.fromarray(l[1]).save(out/(name+"_native_left.png"))
                            PILImage.fromarray(a).save(out/(name+"_health_input_left.png"))
                            snapshots.add(name)
            if origin is None or now-last_tick < .04:
                continue
            last_tick = now
            elapsed = max(0, last_pair-origin)
            if elapsed >= DURATION_NS:
                completed = True
                break
            fresh = (latest_health is not None and now-latest_health[0] <= .20
                     and odom is not None and now-odom[0] <= .20)
            # Mission follows wheel odometry only; it has no access to the injected-fault flag.
            dx = odom[1]-odom_origin[0]
            dy = odom[2]-odom_origin[1]
            progress = math.cos(odom_origin[2])*dx + math.sin(odom_origin[2])*dy
            yaw_error = math.atan2(math.sin(odom_origin[2]-odom[3]), math.cos(odom_origin[2]-odom[3]))
            v = .12 if fresh and armed and elapsed >= 2_000_000_000 and progress < TARGET_M else 0.
            w = float(np.clip(2*yaw_error,-.25,.25)) if v else 0.
            m = TwistStamped()
            m.header.stamp = node.get_clock().now().to_msg()
            m.twist.linear.x, m.twist.angular.z = float(v),float(w)
            command.publish(m)
            if enabled and not armed and fresh and elapsed >= 750_000_000 and elapsed < 2_000_000_000:
                if arm_future is None:
                    arm_future = arm.call_async(Trigger.Request())
                elif arm_future.done():
                    if arm_future.result() is not None and arm_future.result().success:
                        armed = True
                    else:
                        arm_future = None
            if enabled:
                actual_v,actual_w = (gate[1:3] if fresh and gate is not None and now-gate[0] <= .20 else (0.,0.))
            else:
                actual_v,actual_w = v,w
            send(actual_v,actual_w)
            trace.append([last_pair,elapsed,v,w,actual_v,actual_w,progress,odom[4],state,armed])
        if not completed:
            raise ValueError("mission did not complete fixed simulator-time interval")
    finally:
        send(0.,0.)
        write_rows("control.csv",["timestamp_ns","elapsed_ns","requested_v","requested_w","applied_v","applied_w",
                                  "wheel_progress_m","wheel_v","gate_state","armed_once"],trace)
        write_rows("health.csv",["timestamp_ns","elapsed_ns","risk_proxy","visual_quality","imu_health",
                                 "left_contrast","right_contrast","imu_timestamp_ns"],health_trace)
        write_rows("evaluation_only_model_pose.csv",["timestamp_ns","px","py","pz"],truth)
        (out/"receipt.json").write_text(json.dumps({"case":args.case,"source_origin_ns":origin,
             "finished":completed,"armed_once":armed,"shield_enabled":enabled,"live_gazebo":True,
             "ros2_dds":True,"estimator":False,"predictor":False,"covariance_available":False,
             "wheel_odometry_controller":True,"ground_truth_control":False,"hardware":False,
             "fault":"live ROS image pixel blackout" if inject else "none"},indent=2))
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == "__main__":
    main()
