"""Real ROS 2 DDS transport smoke test; synthetic health, no hardware output."""
import json
import time

import rclpy
from geometry_msgs.msg import TwistStamped
from std_msgs.msg import String
from std_srvs.srv import Trigger


def main():
    rclpy.init()
    node = rclpy.create_node("shield_gate_smoke")
    cmd = node.create_publisher(TwistStamped, "/shield_vio/cmd_vel_in", 1)
    health = node.create_publisher(String, "/shield_vio/health", 1)
    arm = node.create_client(Trigger, "/shield_vio/arm")
    output = []
    node.create_subscription(TwistStamped, "/shield_vio/sim_cmd_vel",
                             lambda m: output.append(m.twist.linear.x), 1)
    assert arm.wait_for_service(timeout_sec=15)

    def feed(seconds, v, risk, send=True):
        output.clear()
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
            rclpy.spin_once(node, timeout_sec=0.04)
            time.sleep(0.02)
        assert output, "no output messages received"
        return output[-1]

    assert feed(1.0, 0, 0.1) == 0
    future = arm.call_async(Trigger.Request())
    rclpy.spin_until_future_complete(node, future, timeout_sec=2)
    assert future.result() is not None and future.result().success
    assert abs(feed(0.8, 0.2, 0.1) - 0.15) < 1e-8
    assert abs(feed(0.8, 0.2, 0.5) - 0.0675) < 1e-8
    assert feed(0.8, 0.2, 0.99) == 0
    assert feed(0.8, 0.2, 0.1) == 0
    assert feed(0.5, 0, 0.1) == 0
    future = arm.call_async(Trigger.Request())
    rclpy.spin_until_future_complete(node, future, timeout_sec=2)
    assert future.result() is not None and future.result().success
    assert feed(0.6, 0.1, 0.1) > 0
    assert feed(0.6, 0, 0, send=False) == 0
    print("DDS smoke passed: arm, bounded motion, slowdown, halt latch, watchdog")
    node.destroy_node()
    rclpy.shutdown()


if __name__ == "__main__":
    main()
