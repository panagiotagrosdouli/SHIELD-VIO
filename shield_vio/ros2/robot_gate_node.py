"""ROS 2 Jazzy command-gate prototype. Default output is isolated from hardware."""
from __future__ import annotations

import json
import time

from shield_vio.ros2.command_gate import CommandGate


def main():
    import rclpy
    from geometry_msgs.msg import TwistStamped
    from rclpy.node import Node
    from std_msgs.msg import String
    from std_srvs.srv import Trigger

    class GateNode(Node):
        def __init__(self):
            super().__init__("shield_vio_gate")
            self.gate = CommandGate()
            # Fixed research output; never directly remap to a physical base.
            self.pub = self.create_publisher(TwistStamped, "/shield_vio/sim_cmd_vel", 1)
            self.last_source = {"command": 0, "health": 0}
            self.status = self.create_publisher(String, "/shield_vio/gate_state", 1)
            self.create_subscription(TwistStamped, "/shield_vio/cmd_vel_in", self.command, 1)
            self.create_subscription(String, "/shield_vio/health", self.health, 1)
            self.create_service(Trigger, "/shield_vio/arm", self.arm)
            self.create_service(Trigger, "/shield_vio/disarm", self.disarm)
            # Steady time watchdog must not stop when Gazebo /clock pauses.
            from rclpy.clock import Clock, ClockType
            self.create_timer(0.05, self.tick, clock=Clock(clock_type=ClockType.STEADY_TIME))

        def source_time(self, ns, stream):
            age = self.get_clock().now().nanoseconds - ns
            if ns <= self.last_source[stream] or not 0 <= age <= 250_000_000:
                raise ValueError("stale, future or repeated source timestamp")
            self.last_source[stream] = ns
            return time.monotonic() - age * 1e-9

        def command(self, msg):
            stamp = msg.header.stamp.sec * 1_000_000_000 + msg.header.stamp.nanosec
            t = msg.twist
            try:
                received = self.source_time(stamp, "command")
                if any(x != 0 for x in (t.linear.y, t.linear.z, t.angular.x, t.angular.y)):
                    raise ValueError("nonplanar command")
            except ValueError:
                self.gate.command = None
                self.gate.disarm()
                return
            self.gate.set_command(t.linear.x, t.angular.z, received)

        def health(self, msg):
            try:
                x = json.loads(msg.data)
                if (set(x) != {"stamp_ns", "risk", "covariance_trace", "visual_quality", "imu_health"}
                        or type(x["stamp_ns"]) is not int
                        or any(type(x[k]) not in (int, float) for k in (
                            "risk", "covariance_trace", "visual_quality", "imu_health"))):
                    raise ValueError("invalid health envelope")
                self.gate.set_health(x["risk"], x["covariance_trace"], x["visual_quality"],
                                     x["imu_health"], self.source_time(x["stamp_ns"], "health"))
            except (ValueError, TypeError, KeyError, OverflowError):
                self.gate.health = None
                self.gate.disarm()

        def arm(self, request, response):
            response.success = self.gate.arm(time.monotonic())
            response.message = "armed" if response.success else "requires fresh healthy inputs and zero command"
            return response

        def disarm(self, request, response):
            self.gate.disarm()
            response.success = True
            response.message = "disarmed"
            return response

        def tick(self):
            v, w, state = self.gate.step(time.monotonic())
            msg = TwistStamped()
            msg.header.stamp = self.get_clock().now().to_msg()
            msg.twist.linear.x, msg.twist.angular.z = float(v), float(w)
            self.pub.publish(msg)
            self.status.publish(String(data=state))

    rclpy.init()
    node = GateNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.gate.disarm()
        if rclpy.ok():
            node.tick()
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == "__main__":
    main()
