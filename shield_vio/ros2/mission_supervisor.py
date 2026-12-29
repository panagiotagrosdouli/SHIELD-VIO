"""Simulator-only sole command authority and causal health/graph input gate."""
import argparse
import csv
import json
import math
import time
from pathlib import Path

import cv2
import numpy as np

from shield_vio.ros2.mission_policy import OdomDivergenceGuard, Supervisor
from shield_vio.ros2.sensor_capture import decode_image


def main():
    import rclpy
    from rclpy.clock import Clock, ClockType
    from rclpy.executors import ExternalShutdownException
    from rclpy.signals import SignalHandlerOptions
    from rclpy.parameter import Parameter
    from rclpy.qos import qos_profile_sensor_data
    from geometry_msgs.msg import Twist
    from nav_msgs.msg import Odometry
    from rtabmap_msgs.msg import Info
    from sensor_msgs.msg import CameraInfo, Image, Imu, LaserScan
    from std_msgs.msg import String, Bool

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--mode", choices=("shield", "baseline"), required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--operator-controls", action="store_true")
    p.add_argument("--odom-divergence-guard", action="store_true",
                   help="experimental SHIELD-only latched consistency guard; baseline diagnostic only")
    args = p.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    stream = args.output.open("w", newline="")
    writer = csv.writer(stream)
    writer.writerow(["sim_ns", "wall_s", "state", "heuristic_score", "visual_features",
                     "position_cov_trace_m2", "sensor_ok", "map_ok", "scan_ok",
                     "requested_v", "requested_w", "applied_v", "applied_w",
                     "odom_guard_enabled", "odom_guard_latched", "odom_window_speed_mps"])
    rclpy.init(signal_handler_options=SignalHandlerOptions.NO)
    node = rclpy.create_node("mission_supervisor", parameter_overrides=[
        Parameter("use_sim_time", value=True)])
    import signal
    stopping = False

    def stop_signal(*_):
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGINT, stop_signal)
    signal.signal(signal.SIGTERM, stop_signal)
    policy = Supervisor(args.mode == "shield")
    guard = OdomDivergenceGuard()

    def divergence_hold():
        return args.odom_divergence_guard and args.mode == "shield" and guard.latched
    sim = node.create_publisher(Twist, "/shield_lab/gz_cmd_vel", 1)
    status = node.create_publisher(String, "/mission/supervisor_state", 10)
    telemetry = node.create_publisher(String, "/mission/health_telemetry", 10)
    recent = {}
    manual_hold = False

    def hold(msg):
        nonlocal manual_hold
        manual_hold = msg.data

    if args.operator_controls:
        node.create_subscription(Bool, "/mission/operator_hold", hold, 10)
    last_sim_time = -1
    last_clock_wall = time.monotonic()
    seen = {}
    features = {"left": 0, "right": 0}
    covariance = float("inf")
    orb = cv2.ORB_create(nfeatures=200)
    buffered = {s: {"image": {}, "info": {}} for s in features}
    graph_pubs = {}
    graph_last = -1

    def source(m):
        return m.header.stamp.sec * 10**9 + m.header.stamp.nanosec

    def mark(key, m):
        stamp = source(m)
        if stamp <= seen.get(key, -1):
            return False
        seen[key] = stamp
        recent[key] = (time.monotonic(), stamp)
        return True

    def fresh(key, now, sim_ns, seconds=.5):
        if key not in recent:
            return False
        wall, stamp = recent[key]
        return 0 <= now-wall <= seconds and 0 <= sim_ns-stamp <= seconds*1e9

    def odom(m):
        nonlocal covariance
        if mark("odom", m):
            p = m.pose.pose.position
            guard.observe(source(m), (p.x, p.y, p.z))
            c = np.asarray(m.pose.covariance).reshape(6, 6)
            covariance = float(np.trace(c[:3, :3])) if np.isfinite(c).all() and np.all(
                np.diag(c) >= 0) else float("inf")

    def imu(m):
        a, w = m.linear_acceleration, m.angular_velocity
        if all(math.isfinite(x) for x in (a.x, a.y, a.z, w.x, w.y, w.z)):
            mark("imu", m)

    clearance = False

    def scan(m):
        nonlocal clearance
        if not mark("scan", m):
            return
        # All-around independent guard; same in both arms. No certified stopping distance.
        valid = [r for r in m.ranges if math.isfinite(r) and m.range_min <= r <= m.range_max]
        clearance = bool(valid) and min(valid) > .23

    command = None
    cmd_wall = -float("inf")

    def cmd(m):
        nonlocal command, cmd_wall
        command, cmd_wall = (m.linear.x, m.angular.z), time.monotonic()

    def graph_input(m, side, kind):
        nonlocal graph_last
        t = source(m)
        if kind == "image" and mark(side, m):
            pixels = decode_image(m.data, m.width, m.height, m.step, m.encoding)
            gray = cv2.cvtColor(pixels, cv2.COLOR_RGB2GRAY) if pixels.ndim == 3 else pixels
            features[side] = len(orb.detect(gray, None))
        buf = buffered[side][kind]
        buf[t] = m
        while len(buf) > 15:
            buf.pop(min(buf))
        common = set.intersection(*(set(b) for d in buffered.values() for b in d.values()))
        for stamp in sorted(common):
            if stamp <= graph_last:
                continue
            # Mapping is a recovery input, not motion authority. Keep feeding
            # verified stereo pairs while SHIELD may hold the robot; otherwise a
            # temporary health dip freezes RTAB-Map and leaves Nav2 on a stale map.
            # The experimental divergence latch remains fail-closed and stops
            # admitting frames once the odometry itself is declared inconsistent.
            if not divergence_hold() and min(features.values()) >= 20:
                for s in features:
                    for k in ("info", "image"):
                        graph_pubs[s][k].publish(buffered[s][k][stamp])
            graph_last = stamp
        for d in buffered.values():
            for b in d.values():
                for stamp in list(b):
                    if stamp <= graph_last:
                        del b[stamp]

    for side in features:
        graph_pubs[side] = {}
        for kind, typ, suffix in (("image", Image, "image_rect"), ("info", CameraInfo, "camera_info")):
            graph_pubs[side][kind] = node.create_publisher(typ, f"/mission/slam/{side}/{suffix}", 10)
            node.create_subscription(typ, f"/mission/{side}/{suffix}",
                                     lambda m, s=side, k=kind: graph_input(m, s, k), 10)
    node.create_subscription(Odometry, "/mission/odom", odom, qos_profile_sensor_data)
    node.create_subscription(Imu, "/mission/imu", imu, qos_profile_sensor_data)
    node.create_subscription(LaserScan, "/mission/scan", scan, qos_profile_sensor_data)
    node.create_subscription(Info, "/shield_slam/info", lambda m: mark("map", m), qos_profile_sensor_data)
    node.create_subscription(Twist, "/cmd_vel", cmd, 10)

    def tick():
        nonlocal last_sim_time, last_clock_wall
        now = time.monotonic()
        t = node.get_clock().now().nanoseconds
        if t > last_sim_time:
            last_clock_wall, last_sim_time = now, t
        visual = min(features.values())
        sensor_ok = all(fresh(k, now, t) for k in ("left", "right", "imu", "odom"))
        map_ok = fresh("map", now, t, 3.)
        scan_ok = clearance and fresh("scan", now, t) and now-last_clock_wall <= .5
        score = max(1-min(visual/60., 1.), min(covariance/1., 1.))
        requested = command if now-cmd_wall <= .25 else None
        v, w, state = policy.step(now, requested, scan_ok, sensor_ok, map_ok, score,
                                  odom_consistent=not divergence_hold())
        if manual_hold:
            v, w, state = 0., 0., "OPERATOR_HOLD"
            policy.healthy_since = None
        msg = Twist()
        msg.linear.x, msg.angular.z = v, w
        sim.publish(msg)
        status.publish(String(data=state))
        # Observed health for display only. Not a calibrated probability or truth.
        telemetry.publish(String(data=json.dumps({
            "stamp_ns": t,
            "heuristic_score": score if math.isfinite(score) else None,
            "visual_features": visual,
            "position_cov_trace_m2": covariance if math.isfinite(covariance) else None,
            "sensor_ok": sensor_ok, "map_ok": map_ok, "scan_ok": scan_ok,
            "requested_v": requested[0] if requested is not None and math.isfinite(requested[0]) else None,
            "applied_v": v,
            "applied_w": w,
            "odom_guard_enabled": args.odom_divergence_guard,
            "odom_guard_latched": guard.latched,
            "odom_window_speed_mps": (guard.window_speed_mps if guard.window_speed_mps is not None
                                       and math.isfinite(guard.window_speed_mps) else None),
        }, allow_nan=False)))
        writer.writerow([t, now, state, score, visual, covariance, int(sensor_ok), int(map_ok),
                         int(scan_ok), *(requested or (0., 0.)), v, w,
                         int(args.odom_divergence_guard), int(guard.latched), guard.window_speed_mps])

    node.create_timer(.05, tick, clock=Clock(clock_type=ClockType.STEADY_TIME))
    try:
        while rclpy.ok() and not stopping:
            rclpy.spin_once(node, timeout_sec=.05)
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        if rclpy.ok():
            sim.publish(Twist())
        stream.close()
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == "__main__":
    main()

