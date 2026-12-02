"""Risk-aware Nav2 supervisory lifecycle node with stale-data fallback."""
from __future__ import annotations

from dataclasses import asdict

import rclpy
from action_msgs.srv import CancelGoal
from geometry_msgs.msg import Twist
from nav2_msgs.msg import SpeedLimit
from nav2_msgs.srv import ClearEntireCostmap
from rclpy.action import ActionServer, GoalResponse
from rclpy.lifecycle import LifecycleNode, LifecycleState, TransitionCallbackReturn
from rclpy.qos import qos_profile_sensor_data
from std_msgs.msg import Bool
from std_srvs.srv import Empty

from shield_vio_interfaces.action import Recovery
from shield_vio_interfaces.msg import FailureRisk, SupervisorState
from shield_vio_interfaces.srv import RequestRelocalization
from shield_vio.ros2.runtime import NavigationSupervisorPolicy, ShieldLevel, SupervisorConfig


class NavigationSupervisorNode(LifecycleNode):
    def __init__(self) -> None:
        super().__init__("shield_vio_supervisor")
        self._active = False
        self._risk = None
        self._risk_received_ns = None
        self._decision = None
        self._last_published_speed = None
        self._last_level = ShieldLevel.NORMAL
        # Fail closed until one valid, calibrated prediction is received.
        self._current_level = ShieldLevel.HOLD
        self.declare_parameter("risk_topic", "/shield_vio/failure_risk")
        self.declare_parameter("state_topic", "/shield_vio/supervisor_state")
        self.declare_parameter("speed_limit_topic", "/speed_limit")
        self.declare_parameter("estop_topic", "/shield_vio/emergency_stop")
        self.declare_parameter("cmd_vel_input_topic", "/cmd_vel_smoothed")
        self.declare_parameter("cmd_vel_output_topic", "/cmd_vel")
        self.declare_parameter("risk_timer_period_s", 0.1)
        for name, value in asdict(SupervisorConfig()).items():
            self.declare_parameter(f"policy.{name}", value)

    def on_configure(self, _state: LifecycleState) -> TransitionCallbackReturn:
        try:
            values = {
                name: self.get_parameter(f"policy.{name}").value
                for name in asdict(SupervisorConfig())
            }
            self.policy = NavigationSupervisorPolicy(SupervisorConfig(**values))
            self._state_pub = self.create_lifecycle_publisher(
                SupervisorState,
                str(self.get_parameter("state_topic").value),
                10,
            )
            self._speed_pub = self.create_lifecycle_publisher(
                SpeedLimit,
                str(self.get_parameter("speed_limit_topic").value),
                10,
            )
            self._estop_pub = self.create_lifecycle_publisher(
                Bool,
                str(self.get_parameter("estop_topic").value),
                10,
            )
            self._cmd_vel_pub = self.create_lifecycle_publisher(
                Twist,
                str(self.get_parameter("cmd_vel_output_topic").value),
                10,
            )
            self._cmd_vel_sub = self.create_subscription(
                Twist,
                str(self.get_parameter("cmd_vel_input_topic").value),
                self._on_cmd_vel,
                10,
            )
            self._risk_sub = self.create_subscription(
                FailureRisk,
                str(self.get_parameter("risk_topic").value),
                self._on_risk,
                qos_profile_sensor_data,
            )
            self._cancel_clients = [
                self.create_client(CancelGoal, "/navigate_to_pose/_action/cancel_goal"),
                self.create_client(CancelGoal, "/navigate_through_poses/_action/cancel_goal"),
            ]
            self._globalization_client = self.create_client(
                Empty, "/reinitialize_global_localization"
            )
            self._global_costmap_client = self.create_client(
                ClearEntireCostmap, "/global_costmap/clear_entirely_global_costmap"
            )
            self._local_costmap_client = self.create_client(
                ClearEntireCostmap, "/local_costmap/clear_entirely_local_costmap"
            )
            self._relocalize_service = self.create_service(
                RequestRelocalization,
                "/shield_vio/request_relocalization",
                self._on_relocalize_request,
            )
            self._recovery_action = ActionServer(
                self,
                Recovery,
                "/shield_vio/recovery",
                execute_callback=self._execute_recovery,
                goal_callback=self._goal_callback,
            )
            self._timer_period = float(self.get_parameter("risk_timer_period_s").value)
            if self._timer_period <= 0.0:
                raise ValueError("risk_timer_period_s must be positive")
            self._timer = None
            return TransitionCallbackReturn.SUCCESS
        except Exception as exc:
            self.get_logger().error(f"supervisor configuration failed: {exc}")
            return TransitionCallbackReturn.FAILURE

    def on_activate(self, _state: LifecycleState) -> TransitionCallbackReturn:
        self._state_pub.on_activate()
        self._speed_pub.on_activate()
        self._estop_pub.on_activate()
        self._cmd_vel_pub.on_activate()
        self._active = True
        self._timer = self.create_timer(self._timer_period, self._tick)
        return TransitionCallbackReturn.SUCCESS

    def on_deactivate(self, _state: LifecycleState) -> TransitionCallbackReturn:
        # Send a final zero command and assert the stop signal before the
        # lifecycle publishers become inactive.
        self._cmd_vel_pub.publish(Twist())
        self._estop_pub.publish(Bool(data=True))
        self._current_level = ShieldLevel.EMERGENCY_STOP
        self._active = False
        if self._timer is not None:
            self._timer.cancel()
            self._timer = None
        self._state_pub.on_deactivate()
        self._speed_pub.on_deactivate()
        self._estop_pub.on_deactivate()
        self._cmd_vel_pub.on_deactivate()
        return TransitionCallbackReturn.SUCCESS

    def on_cleanup(self, _state: LifecycleState) -> TransitionCallbackReturn:
        self._active = False
        self._risk_sub = None
        self._cmd_vel_sub = None
        self._timer = None
        self._recovery_action = None
        return TransitionCallbackReturn.SUCCESS

    def _on_risk(self, msg: FailureRisk) -> None:
        self._risk = msg
        self._risk_received_ns = self.get_clock().now().nanoseconds
        if not self._active:
            return
        if msg.valid and msg.calibrated:
            try:
                self._decision = self.policy.update(
                    msg.calibrated_probabilities,
                    horizons_s=msg.horizons_s,
                    age_s=0.0,
                )
            except ValueError as exc:
                self.get_logger().error(f"invalid failure-risk message; entering HOLD: {exc}")
                self._decision = self.policy.update(None)
        else:
            self._decision = self.policy.update(None)
        peak = max(msg.calibrated_probabilities, default=0.0) if msg.valid and msg.calibrated else 0.0
        self._apply(self._decision, peak, 0.0)

    def _tick(self) -> None:
        if not self._active:
            return
        now_ns = self.get_clock().now().nanoseconds
        age_s = (
            self.policy.config.stale_halt_s + 1.0
            if self._risk_received_ns is None
            else max(0.0, (now_ns - self._risk_received_ns) * 1e-9)
        )
        peak = (
            max(self._risk.calibrated_probabilities, default=0.0)
            if self._risk is not None and self._risk.valid and self._risk.calibrated
            else 0.0
        )
        if age_s >= self.policy.config.stale_hold_s:
            self._decision = self.policy.update(None, age_s=age_s)
        self._apply(self._decision, peak, age_s)

    def _apply(self, decision, peak_risk: float, age_s: float) -> None:
        if decision is None:
            return
        if decision.speed_fraction != self._last_published_speed:
            speed = SpeedLimit()
            speed.header.stamp = self.get_clock().now().to_msg()
            speed.percentage = True
            # Nav2 reserves zero for no limit. HOLD/HALT pair a 1% cap with
            # goal cancellation; emergency stop is a separate mux lock.
            speed.speed_limit = 0.0 if decision.speed_fraction >= 1.0 else max(1.0, 100.0 * decision.speed_fraction)
            self._speed_pub.publish(speed)
            self._last_published_speed = decision.speed_fraction

        if decision.emergency_stop:
            estop = Bool()
            estop.data = True
            self._estop_pub.publish(estop)
        elif self._last_level is ShieldLevel.EMERGENCY_STOP:
            estop = Bool()
            estop.data = False
            self._estop_pub.publish(estop)

        self._current_level = decision.level

        if decision.cancel_navigation and self._last_level < ShieldLevel.HOLD:
            self._cancel_all_navigation_goals()
        if decision.request_relocalization and self._last_level < ShieldLevel.HOLD:
            self._request_relocalization()
        if decision.level >= ShieldLevel.HALT and self._last_level < ShieldLevel.HALT:
            self._clear_costmaps()

        state = SupervisorState()
        state.header.stamp = self.get_clock().now().to_msg()
        state.level = int(decision.level)
        state.speed_fraction = float(decision.speed_fraction)
        state.peak_failure_probability = float(peak_risk)
        state.risk_age_s = float(age_s) if age_s != float("inf") else 1e9
        state.navigation_cancelled = bool(decision.cancel_navigation)
        state.emergency_stop_active = bool(decision.emergency_stop)
        state.relocalization_requested = bool(decision.request_relocalization)
        state.reason = str(decision.reason)
        self._state_pub.publish(state)
        self._last_level = decision.level

    def _on_cmd_vel(self, msg: Twist) -> None:
        if not self._active:
            return
        command = Twist()
        if self._current_level < ShieldLevel.HOLD:
            command = msg
        self._cmd_vel_pub.publish(command)

    def _cancel_all_navigation_goals(self) -> None:
        for client in self._cancel_clients:
            if not client.service_is_ready():
                continue
            request = CancelGoal.Request()
            # An all-zero UUID with a zero timestamp is the ROS action protocol's
            # cancel-all request. The supervisor never forges an individual goal ID.
            request.goal_info.goal_id.uuid = [0] * 16
            request.goal_info.stamp.sec = 0
            request.goal_info.stamp.nanosec = 0
            client.call_async(request)

    def _request_relocalization(self) -> None:
        if self._globalization_client.service_is_ready():
            self._globalization_client.call_async(Empty.Request())
        else:
            self.get_logger().warning("relocalization requested but Nav2 localization service is unavailable")

    def _clear_costmaps(self) -> None:
        request = ClearEntireCostmap.Request()
        for client in (self._global_costmap_client, self._local_costmap_client):
            if client.service_is_ready():
                client.call_async(request)

    def _on_relocalize_request(self, request, response):
        del request
        response.accepted = bool(self._globalization_client.service_is_ready())
        response.message = "relocalization request forwarded" if response.accepted else "localization service unavailable"
        if response.accepted:
            self._request_relocalization()
        return response

    @staticmethod
    def _goal_callback(_goal_request):
        return GoalResponse.ACCEPT

    async def _execute_recovery(self, goal_handle):
        goal = goal_handle.request
        feedback = Recovery.Feedback()
        if goal.behavior == Recovery.CLEAR_COSTMAPS:
            feedback.state = "clearing global and local costmaps"
            goal_handle.publish_feedback(feedback)
            ready = [client for client in (self._global_costmap_client, self._local_costmap_client) if client.service_is_ready()]
            if len(ready) != 2:
                goal_handle.abort()
                return Recovery.Result(success=False, message="costmap clear services are not both available")
            results = await _gather_calls(ready, [ClearEntireCostmap.Request(), ClearEntireCostmap.Request()])
            succeeded = all(item is not None for item in results)
        elif goal.behavior == Recovery.REQUEST_RELOCALIZATION:
            feedback.state = "requesting global relocalization"
            goal_handle.publish_feedback(feedback)
            if not self._globalization_client.service_is_ready():
                goal_handle.abort()
                return Recovery.Result(success=False, message="global localization service is unavailable")
            response = await self._globalization_client.call_async(Empty.Request())
            succeeded = response is not None
        else:
            goal_handle.abort()
            return Recovery.Result(success=False, message="REPLAN is owned by the configured Nav2 behavior tree")
        if succeeded:
            goal_handle.succeed()
            return Recovery.Result(success=True, message="recovery request completed")
        goal_handle.abort()
        return Recovery.Result(success=False, message="recovery service returned no response")


async def _gather_calls(clients, requests):
    import asyncio

    return await asyncio.gather(*(client.call_async(request) for client, request in zip(clients, requests)))


def main(args=None) -> None:
    rclpy.init(args=args)
    node = NavigationSupervisorNode()
    try:
        rclpy.spin(node)
    finally:
        node.destroy_node()
        rclpy.shutdown()
