"""Nav2 action-driven repeated visits; goal coordinates use only estimated map TF."""
import argparse
import json
import math
import time
from pathlib import Path

from shield_vio.ros2.simulation_profiles import SCENES, goal_route
from shield_vio.ros2.mission_recovery import MissionRecoveryCoordinator, Phase


_MOTION_PERMITTED_STATES = frozenset(("RUN", "SLOW"))


def _goal_interlock_reason(supervisor_state):
    """Return a fail-closed reason for a non-permitted supervisor state.

    ``UNKNOWN`` is tolerated during startup because the first status message
    may arrive after the Nav2 action server. Once a concrete state is seen,
    only RUN and SLOW may keep a goal active.
    """
    if supervisor_state in ("UNKNOWN", "IDLE_READY") or supervisor_state in _MOTION_PERMITTED_STATES:
        return None
    return f"supervisor state {supervisor_state!r} is not motion-permitted"


def _startup_inputs_ready(readiness):
    """Only real estimated map/TF and a running simulation can enable Nav2."""
    return bool(readiness["map_ready"] and readiness["tf"] and readiness["odom_tf"]
                and readiness["clock_ns"] > 0 and readiness["fault_relay"] > 0)


class _ManagedStartup:
    """Issue a single non-blocking STARTUP request; never retry a partial bringup."""

    def __init__(self):
        self.future = None
        self.status = "waiting_for_inputs"

    def step(self, inputs_ready, client, request):
        if self.status == "succeeded":
            return True
        if self.future is None:
            if not inputs_ready or not client.service_is_ready():
                return False
            self.future = client.call_async(request)
            self.status = "requested"
            return False
        if not self.future.done():
            return False
        try:
            if not self.future.result().success:
                raise RuntimeError("Nav2 lifecycle manager rejected STARTUP")
        except Exception:
            self.status = "failed"
            raise
        self.status = "succeeded"
        return True


def main():
    import rclpy
    from action_msgs.msg import GoalStatus
    from geometry_msgs.msg import PoseStamped
    from nav2_msgs.action import NavigateToPose
    from nav2_msgs.srv import ManageLifecycleNodes
    from nav_msgs.msg import OccupancyGrid, Odometry
    from rclpy.action import ActionClient
    from rclpy.qos import QoSProfile, DurabilityPolicy
    from rclpy.time import Time
    from rclpy.parameter import Parameter
    from std_msgs.msg import UInt64, String
    from lifecycle_msgs.srv import GetState
    from lifecycle_msgs.msg import State
    from rclpy.executors import ExternalShutdownException
    from tf2_ros import Buffer, TransformListener, TransformException

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--deadline", type=float, default=None)
    p.add_argument("--scene", choices=SCENES, default="lab")
    p.add_argument("--interactive", action="store_true", help="announce readiness, never send goals")
    p.add_argument("--smoke", action="store_true", help="one short goal in an existing interactive session")
    p.add_argument("--manage-startup", action="store_true",
                   help="start our private Nav2 lifecycle manager after estimated map/TF readiness")
    p.add_argument("--allow-recovery", action="store_true",
                   help="opt into evidence-gated restart and replan after a supervisor stop")
    p.add_argument("--enforce-goal-interlock", action="store_true",
                   help="cancel active goals on supervisor stop without recovery replan")
    p.add_argument("--recovery-timeout", type=float, default=120.)
    p.add_argument("--recovery-dwell", type=float, default=2.)
    p.add_argument("--recovery-epoch-topic", default="/mission/recovery_epoch")
    args = p.parse_args()
    if args.deadline is None:
        args.deadline = (90. if args.smoke else 360.) if args.scene == "indoor" else 240.
    if not math.isfinite(args.deadline) or args.deadline <= 0:
        p.error("--deadline must be positive and finite")
    if not math.isfinite(args.recovery_timeout) or args.recovery_timeout <= 0:
        p.error("--recovery-timeout must be positive and finite")
    if not math.isfinite(args.recovery_dwell) or args.recovery_dwell < 0:
        p.error("--recovery-dwell must be nonnegative and finite")
    goals = goal_route(args.scene, args.smoke)
    if args.smoke and args.interactive:
        p.error("--smoke and --interactive are mutually exclusive")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    rclpy.init()
    node = rclpy.create_node("mission_nav2_smoke" if args.smoke else "mission_nav2", parameter_overrides=[
        Parameter("use_sim_time", value=True)])
    buffer = Buffer()
    listener = TransformListener(buffer, node)  # noqa: F841
    client = ActionClient(node, NavigateToPose, "/navigate_to_pose")
    lifecycle_names = ("controller_server", "planner_server", "bt_navigator",
                       "behavior_server", "velocity_smoother", "collision_monitor")
    lifecycle = {name: node.create_client(GetState, f"/{name}/get_state")
                 for name in lifecycle_names}
    manager = (node.create_client(ManageLifecycleNodes, "/lifecycle_manager_navigation/manage_nodes")
               if args.manage_startup else None)
    startup = _ManagedStartup() if manager is not None else None
    startup_request = ManageLifecycleNodes.Request()
    startup_request.command = ManageLifecycleNodes.Request.STARTUP
    pending, checked, lifecycle_states = {}, {}, {}
    last_request = {}
    start_pub = node.create_publisher(UInt64, "/mission/start_ns", 10)
    map_ready = False
    last_readiness = {}
    state = "UNKNOWN"
    health = {"sensor_ok": False, "map_ok": False, "scan_ok": False}
    recovery_epoch = 0
    latest_odom_stamp = -1
    latest_tf_stamp = -1

    def grid(m):
        nonlocal map_ready
        map_ready = bool(m.data) and any(x == 0 for x in m.data)

    def supervisor(m):
        nonlocal state
        state = m.data

    def telemetry(m):
        nonlocal health
        try:
            value = json.loads(m.data)
            health = {key: bool(value.get(key, False))
                      for key in ("sensor_ok", "map_ok", "scan_ok")}
        except (TypeError, ValueError, json.JSONDecodeError):
            health = {"sensor_ok": False, "map_ok": False, "scan_ok": False}

    def epoch(m):
        nonlocal recovery_epoch
        if m.data > recovery_epoch:
            recovery_epoch = m.data

    def odom(m):
        nonlocal latest_odom_stamp
        stamp = m.header.stamp.sec * 10**9 + m.header.stamp.nanosec
        if stamp > latest_odom_stamp:
            latest_odom_stamp = stamp

    node.create_subscription(OccupancyGrid, "/map", grid,
                             QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL))
    node.create_subscription(String, "/mission/supervisor_state", supervisor, 10)
    node.create_subscription(String, "/mission/health_telemetry", telemetry, 10)
    node.create_subscription(UInt64, args.recovery_epoch_topic, epoch, 10)
    node.create_subscription(Odometry, "/mission/odom", odom, 20)
    result = {"interactive": args.interactive, "goal_count": 0 if args.interactive else len(goals),
              "goals": [], "mission_started": False, "confirmatory": False,
              "recovery_required": False}
    result["scene"] = args.scene
    active = None
    mission_aborted = False
    recovery = (MissionRecoveryCoordinator(args.recovery_timeout, args.recovery_dwell)
                if args.allow_recovery else None)
    recovery_token = None
    recovery_goal_id = None
    recovery_baseline_epoch = 0
    result["recovery_attempts"] = []

    def now():
        return node.get_clock().now().nanoseconds

    def spin_until(test, wall_end, sim_end=None):
        while rclpy.ok() and time.monotonic() < wall_end and (sim_end is None or now() < sim_end):
            if test():
                return True
            rclpy.spin_once(node, timeout_sec=.1)
        return False

    def sample_recovery_tf():
        nonlocal latest_tf_stamp
        try:
            stamped = buffer.lookup_transform("map", "base_link", Time())
            stamp = stamped.header.stamp.sec * 10**9 + stamped.header.stamp.nanosec
            if stamp > latest_tf_stamp:
                latest_tf_stamp = stamp
            return True
        except TransformException:
            return False

    def wait_for_recovery(wall_end, sim_end):
        """Consume only externally observed evidence; never synthesize an epoch."""
        while (rclpy.ok() and time.monotonic() < wall_end
               and (sim_end is None or now() < sim_end)):
            wall = time.monotonic()
            if recovery.phase is Phase.RESTART_PENDING and recovery_epoch > recovery_baseline_epoch:
                recovery.observe_restart_epoch(wall, recovery_token, epoch=recovery_epoch)
            sample_recovery_tf()
            if recovery.phase is Phase.LOCALIZE:
                recovery.observe_localization(
                    wall, recovery_token, epoch=recovery_epoch,
                    odom_stamp_ns=latest_odom_stamp, tf_stamp_ns=latest_tf_stamp,
                    map_tf_available=latest_tf_stamp >= 0)
            if recovery.phase is Phase.TRANSFER_PENDING:
                recovery.ready_for_replan(
                    wall, recovery_token, supervisor_state=state,
                    health_ok=all(health.values()))
            if recovery.phase is Phase.REPLAN_PENDING:
                return True
            if recovery.phase is Phase.FAILED:
                return False
            rclpy.spin_once(node, timeout_sec=.1)
        return False

    origin = None

    def ready():
        nonlocal origin, latest_tf_stamp
        wall = time.monotonic()
        last_readiness.update(map_ready=map_ready, action_server=client.server_is_ready(),
                              clock_ns=now(), fault_relay=start_pub.get_subscription_count(),
                              tf=False, odom_tf=False, lifecycle_active=False,
                              lifecycle_states=lifecycle_states.copy(),
                              lifecycle_services={n: c.service_is_ready() for n, c in lifecycle.items()})
        # The local costmap needs odom->base_link, the global costmap map->base_link.
        # Neither transform may be supplied by simulator truth.
        for frame, key in (("odom", "odom_tf"), ("map", "tf")):
            try:
                stamped = buffer.lookup_transform(frame, "base_link", Time())
                transform = stamped.transform
                last_readiness[key] = True
                last_readiness.pop(key + "_error", None)
                if frame == "map":
                    origin = transform
                    stamp = stamped.header.stamp.sec * 10**9 + stamped.header.stamp.nanosec
                    if stamp > latest_tf_stamp:
                        latest_tf_stamp = stamp
            except TransformException as exc:
                last_readiness[key + "_error"] = str(exc)
        inputs_ready = _startup_inputs_ready(last_readiness)
        if startup is not None:
            last_readiness["lifecycle_manager_service"] = manager.service_is_ready()
            try:
                # Do not compete for get_state callbacks while lifecycle transitions run.
                active = startup.step(inputs_ready, manager, startup_request)
            finally:
                last_readiness["lifecycle_startup"] = startup.status
            if not active:
                return False
        for name, service in lifecycle.items():
            future = pending.get(name)
            if future is not None and future.done():
                try:
                    response = future.result()
                    lifecycle_states[name] = response.current_state.id
                    checked[name] = wall
                except Exception as exc:
                    node.get_logger().warn(f"Lifecycle probe {name}: {exc}")
                pending.pop(name, None)
            elif future is not None and wall-last_request[name] > 4.:
                service.remove_pending_request(future)
                future.cancel()
                pending.pop(name, None)
            if name not in pending and wall-last_request.get(name, -float("inf")) > .7 and service.service_is_ready():
                pending[name] = service.call_async(GetState.Request())
                last_request[name] = wall
        active_fresh = all(lifecycle_states.get(name) == State.PRIMARY_STATE_ACTIVE
                           and wall-checked.get(name, -float("inf")) < 8.
                           for name in lifecycle_names)
        last_readiness.update(lifecycle_active=active_fresh,
                              lifecycle_states=lifecycle_states.copy())
        return bool(inputs_ready and active_fresh and last_readiness["action_server"])

    try:
        if not spin_until(ready, time.monotonic()+180):
            raise RuntimeError("no initialized VIO/map/fully active Nav2 within startup window")
        q = origin.rotation
        yaw = math.atan2(2*(q.w*q.z+q.x*q.y), 1-2*(q.y*q.y+q.z*q.z))
        x0, y0 = origin.translation.x, origin.translation.y
        c, s = math.cos(yaw), math.sin(yaw)
        start = now()
        result.update(mission_started=True, start_ns=start, map_origin=[x0,y0,yaw],
                      last_readiness=last_readiness.copy(), smoke=args.smoke)
        if not args.smoke or args.scene == "indoor":
            start_pub.publish(UInt64(data=start))
        if args.interactive:
            result["ready_ns"] = start
            args.output.write_text(json.dumps(result, indent=2)+"\n")
            print("READY: use RViz Navigation2 panel to send goals", flush=True)
            next_announce = 0.
            while rclpy.ok():
                rclpy.spin_once(node, timeout_sec=.2)
                if time.monotonic() >= next_announce:
                    start_pub.publish(UInt64(data=start))
                    next_announce = time.monotonic()+1.
            return
        sim_end = start + int(args.deadline*1e9)
        wall_end = time.monotonic()+(420 if args.scene == "indoor" and args.smoke else 900)
        # Two circuits including explicit revisits. Goals are not simulator truth.
        # The route was selected before readiness; transform from the estimated initial pose.
        for index, (x, y, angle) in enumerate(goals):
            record = {"index": index, "attempts": [], "succeeded": False}
            result["goals"].append(record)
            for _ in range(3):
                if now() >= sim_end or time.monotonic() >= wall_end:
                    break
                goal = NavigateToPose.Goal()
                goal.pose = PoseStamped()
                goal.pose.header.frame_id = "map"
                goal.pose.header.stamp = node.get_clock().now().to_msg()
                goal.pose.pose.position.x, goal.pose.pose.position.y = x0+c*x-s*y, y0+s*x+c*y
                goal.pose.pose.orientation.z = math.sin((yaw+angle)/2)
                goal.pose.pose.orientation.w = math.cos((yaw+angle)/2)
                entry = {"start_ns": now(), "target_xy": [goal.pose.pose.position.x,
                                                          goal.pose.pose.position.y]}
                record["attempts"].append(entry)
                future = client.send_goal_async(goal)
                if not spin_until(future.done, time.monotonic()+15, sim_end):
                    entry["status"] = "send_timeout"
                    # A late acceptance could still move; terminate instead of issuing a second goal.
                    raise RuntimeError("goal acknowledgement timeout")
                active = future.result()
                if not active.accepted:
                    active = None
                    entry["status"] = "rejected"
                    break
                if recovery is not None and recovery.phase is Phase.REPLAN_PENDING:
                    if not recovery.acknowledge_replan(time.monotonic(), recovery_token,
                                                      goal=recovery_goal_id):
                        result["error"] = recovery.reason or "replan acknowledgement rejected"
                        mission_aborted = True
                        active = None
                        break
                done = active.get_result_async()
                while (rclpy.ok() and not done.done() and time.monotonic() < wall_end
                       and now() < sim_end):
                    reason = _goal_interlock_reason(state)
                    if reason is not None and (args.allow_recovery or args.enforce_goal_interlock):
                        if recovery is not None:
                            recovery_goal_id = f"goal-{index}-attempt-{len(record['attempts'])}"
                            recovery_baseline_epoch = recovery_epoch
                            recovery_token = recovery.begin(
                                time.monotonic(), recovery_goal_id,
                                epoch=recovery_epoch, odom_stamp_ns=latest_odom_stamp,
                                tf_stamp_ns=latest_tf_stamp)
                        cancel = active.cancel_goal_async()
                        cancelled = False
                        if spin_until(cancel.done, time.monotonic()+10):
                            response = cancel.result()
                            if response is not None and response.goals_canceling:
                                if spin_until(done.done, time.monotonic()+10):
                                    terminal = done.result()
                                    cancelled = (terminal is not None and
                                                 terminal.status == GoalStatus.STATUS_CANCELED)
                        if not cancelled:
                            entry.update(status="cancel_unconfirmed", end_ns=now())
                            result["error"] = "Nav2 cancellation not confirmed"
                            mission_aborted = True
                            break
                        if recovery is not None and recovery_token is not None:
                            recovery.confirm_cancel(time.monotonic(), recovery_token,
                                                    cancelled=cancelled,
                                                    supervisor_state=state)
                            recovery.confirm_cancel(time.monotonic(), recovery_token,
                                                    cancelled=cancelled,
                                                    supervisor_state=state)
                        entry.update(status="cancelled_by_supervisor", supervisor_state=state,
                                     interlock_reason=reason, end_ns=now())
                        result.update(recovery_required=True, recovery_reason=reason,
                                      recovery_supervisor_state=state, error=reason)
                        active = None
                        if recovery is None or recovery_token is None or not wait_for_recovery(wall_end, sim_end):
                            result["recovery_phase"] = recovery.phase.name if recovery is not None else None
                            result["recovery_contract_reason"] = recovery.reason if recovery is not None else None
                            result["recovery_epoch_observed"] = recovery_epoch
                            result["recovery_last_supervisor_state"] = state
                            result["recovery_latest_odom_stamp_ns"] = latest_odom_stamp
                            result["recovery_latest_tf_stamp_ns"] = latest_tf_stamp
                            result["recovery_last_health"] = health.copy()
                            result["error"] = (recovery.reason if recovery is not None and recovery.reason
                                               else (f"recovery did not reach replan; phase={result['recovery_phase']}"
                                                     if recovery is not None else reason))
                            mission_aborted = True
                        else:
                            result["recovery_attempts"].append({
                                "goal_id": recovery_goal_id, "epoch": recovery_epoch,
                                "phase": recovery.phase.name})
                        break
                    rclpy.spin_once(node, timeout_sec=.1)
                if mission_aborted:
                    break
                if recovery is not None and recovery.phase is Phase.REPLAN_PENDING:
                    continue
                if not done.done():
                    cancel = active.cancel_goal_async()
                    spin_until(cancel.done, time.monotonic()+10)
                    entry["status"] = "deadline"
                    active = None
                    break
                reply = done.result()
                active = None
                entry.update(status=int(reply.status), end_ns=now())
                if reply.status == GoalStatus.STATUS_SUCCEEDED:
                    record["succeeded"] = True
                    break
                # Automatic replanning after failure; supervisor retains motion authority.
                if not spin_until(lambda: state in ("RUN","SLOW","IDLE_READY"),
                                  min(wall_end,time.monotonic()+45), sim_end):
                    break
            if not record["succeeded"]:
                break
            if mission_aborted:
                break
        result["end_ns"] = now()
    except (KeyboardInterrupt, ExternalShutdownException):
        if not args.interactive:
            result["error"] = "interrupted"
    except Exception as exc:
        result["error"] = str(exc)
        result["last_readiness"] = last_readiness
    finally:
        if active is not None:
            try:
                f = active.cancel_goal_async()
                spin_until(f.done,time.monotonic()+5)
            except Exception:
                pass
        result["completed_goals"] = sum(x["succeeded"] for x in result["goals"])
        result["mission_complete"] = not args.interactive and result["completed_goals"] == result["goal_count"]
        args.output.write_text(json.dumps(result,indent=2)+"\n")
        print(json.dumps(result,indent=2),flush=True)
        node.destroy_node()
        rclpy.try_shutdown()
    if not result["mission_started"] or "error" in result or ((args.smoke or (args.scene == "indoor" and not args.interactive)) and not result["mission_complete"]):
        raise SystemExit(1)


if __name__ == "__main__":
    main()

