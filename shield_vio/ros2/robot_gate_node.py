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
            self.declare_parameter("output_topic", "/shield_vio/sim_cmd_vel")
            output = self.get_parameter("output_topic").value
            if output == "/shield_vio/cmd_vel_in":
                raise ValueError("command loop")
            self.pub = self.create_publisher(TwistStamped, output, 1)
            self.status = self.create_publisher(String, "/shield_vio/gate_state", 1)
            self.create_subscription(TwistStamped, "/shield_vio/cmd_vel_in", self.command, 1)
            self.create_subscription(String, "/shield_vio/health", self.health, 1)
            self.create_service(Trigger, "/shield_vio/arm", self.arm)
            self.create_service(Trigger, "/shield_vio/disarm", self.disarm)
            # Steady time watchdog must not stop when Gazebo /clock pauses.
            from rclpy.clock import Clock, ClockType
            self.create_timer(0.05, self.tick, clock=Clock(clock_type=ClockType.STEADY_TIME))

        def stamp_fresh(self, ns):
            age = self.get_clock().now().nanoseconds - ns
            return ns > 0 and 0 <= age <= 250_000_000

        def command(self, msg):
            stamp = msg.header.stamp.sec * 1_000_000_000 + msg.header.stamp.nanosec
            t = msg.twist
            if (not self.stamp_fresh(stamp)
                    or any(x != 0 for x in (t.linear.y, t.linear.z, t.angular.x, t.angular.y))):
                self.gate.command = None
                self.gate.disarm()
                return
            self.gate.set_command(t.linear.x, t.angular.z, time.monotonic())

        def health(self, msg):
            try:
                x = json.loads(msg.data)
                if (set(x) != {"stamp_ns", "risk", "covariance_trace", "visual_quality", "imu_health"}
                        or type(x["stamp_ns"]) is not int or not self.stamp_fresh(x["stamp_ns"])
                        or any(type(x[k]) not in (int, float) for k in (
                            "risk", "covariance_trace", "visual_quality", "imu_health"))):
                    raise ValueError("invalid health envelope")
                self.gate.set_health(x["risk"], x["covariance_trace"], x["visual_quality"],
                                     x["imu_health"], time.monotonic())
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
            msg.twist.linear.x, msg.twist.angular.z = v, w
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
        node.tick()
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == "__main__":
    main()
