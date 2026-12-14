"""Isolated Gazebo wheel-odometry integration smoke. No physical hardware."""
import csv
import json
import time

import rclpy
from geometry_msgs.msg import Twist, TwistStamped
from nav_msgs.msg import Odometry
from std_msgs.msg import String
from std_srvs.srv import Trigger


def main():
    rclpy.init()
    node = rclpy.create_node("shield_lab_gazebo_smoke")
    cmd = node.create_publisher(TwistStamped, "/shield_vio/cmd_vel_in", 1)
    health = node.create_publisher(String, "/shield_vio/health", 1)
    sim = node.create_publisher(Twist, "/shield_lab/gz_cmd_vel", 1)
    arm = node.create_client(Trigger, "/shield_vio/arm")
    odom, gate = [], []
    rows = []
    start = time.monotonic()

    def relay(msg):
        gate.append((time.monotonic(), msg.twist.linear.x))
        sim.publish(msg.twist)

    def receive(msg):
        odom.append((time.monotonic(), msg.pose.pose.position.x, msg.twist.twist.linear.x))

    node.create_subscription(TwistStamped, "/shield_vio/sim_cmd_vel", relay, 1)
    node.create_subscription(Odometry, "/shield_lab/odom", receive, 10)
    assert arm.wait_for_service(timeout_sec=30)

    def feed(phase, seconds, v, risk, send=True):
        until = time.monotonic() + seconds
        while time.monotonic() < until:
            if send:
                stamp = node.get_clock().now()
                m = TwistStamped()
                m.header.stamp = stamp.to_msg()
                m.twist.linear.x = float(v)
                cmd.publish(m)
                health.publish(String(data=json.dumps({
                    "stamp_ns": stamp.nanoseconds, "risk": risk, "covariance_trace": 0.2,
                    "visual_quality": 0.9, "imu_health": 0.9})))
            rclpy.spin_once(node, timeout_sec=0.02)
            time.sleep(0.01)
            if odom and gate:
                rows.append([time.monotonic() - start, phase, odom[-1][1], odom[-1][2], gate[-1][1]])
        assert odom and gate, "missing simulator odometry or gate output"
        assert time.monotonic() - odom[-1][0] < 0.5, "stale odometry"
        assert time.monotonic() - gate[-1][0] < 0.25, "stale gate output"
        return odom[-1][1], odom[-1][2], gate[-1][1]

    def enable():
        f = arm.call_async(Trigger.Request())
        rclpy.spin_until_future_complete(node, f, timeout_sec=2)
        assert f.result() is not None and f.result().success

    try:
        # Discovery / startup: keep the robot disarmed.
        deadline = time.monotonic() + 40
        while (not odom or not gate) and time.monotonic() < deadline:
            rclpy.spin_once(node, timeout_sec=0.1)
        initial = feed("disarmed", 1, 0, 0.1)
        enable()
        move = feed("move", 3, 0.15, 0.1)
        slow = feed("slow", 3, 0.15, 0.5)
        stopped = feed("critical", 2, 0.15, 0.99)
        latched = feed("latched", 2, 0.15, 0.1)
        assert move[0] - initial[0] > 0.10 and move[1] > 0.08
        assert 0.02 < slow[1] < move[1] * 0.8
        assert abs(stopped[1]) < 0.02 and stopped[2] == 0
        assert abs(latched[0] - stopped[0]) < 0.03 and latched[2] == 0
        feed("rearm_zero", 1, 0, 0.1)
        enable()
        feed("move_again", 2, 0.10, 0.1)
        watchdog = feed("watchdog", 2, 0, 0, send=False)
        assert abs(watchdog[1]) < 0.02 and watchdog[2] == 0
        report = {"synthetic_health": True, "hardware": False, "estimator": False,
                  "wheel_odometry_only": True, "move_mps": move[1], "slow_mps": slow[1],
                  "stop_mps": stopped[1], "watchdog_mps": watchdog[1],
                  "post_stop_drift_m": abs(latched[0] - stopped[0]), "passed": True}
        with open("gazebo_summary.json", "w") as stream:
            json.dump(report, stream, indent=2)
        print(json.dumps(report))
    finally:
        sim.publish(Twist())
        with open("gazebo_trace.csv", "w", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(["wall_time_s", "phase", "wheel_odom_x", "wheel_odom_vx", "gate_vx"])
            writer.writerows(rows)
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == "__main__":
    main()
