"""Nav2 action-driven repeated visits; goal coordinates use only estimated map TF."""
import argparse
import json
import math
import time
from pathlib import Path

from shield_vio.ros2.simulation_profiles import SCENES, goal_route


_MOTION_PERMITTED_STATES = frozenset(("RUN", "SLOW"))
_RECOVERY_READY_STATES = frozenset(("RUN", "SLOW", "WAIT_COMMAND"))
_RECOVERABLE_INTERLOCK_STATES = frozenset(("HOLD_RELOCALIZE", "HOLD_DIVERGENCE"))


def _goal_interlock_reason(supervisor_state):
    """Return a fail-closed reason for a non-permitted supervisor state.

    ``UNKNOWN`` is tolerated during startup because the first status message
    may arrive after the Nav2 action server. Once a concrete state is seen,
    only RUN and SLOW may keep a goal active.
    """
    if supervisor_state == "UNKNOWN" or supervisor_state in _MOTION_PERMITTED_STATES:
        return None
    return f"supervisor state {supervisor_state!r} is not motion-permitted"


def _can_replan_after_interlock(state, cancellation):
    """Allow a new Nav2 goal only after an observed, terminal safe stop.

    A SHIELD health hold is recoverable: the active goal must be cancelled,
    the cancellation must reach a terminal state, and health must return to a
    zero-command or motion-permitted state before a fresh goal is sent.  This
    helper deliberately excludes independent and operator stops, which need
    an explicit higher-level decision instead of automatic motion recovery.
    """
    return bool(cancellation.get("cancel_confirmed")) and state in _RECOVERABLE_INTERLOCK_STATES


class _GoalStartupInterlock:
    """Bounded healthy zero-command pauses; never forgive a real hold.

    WAIT_COMMAND and RECOVERY_DWELL apply zero velocity in the supervisor.
    Allow these states briefly even after RUN, e.g. while Nav2 replans or
    completes its action. A continuous pause shares one wall-clock budget;
    switching between the two zero states cannot extend it.
    """
    def __init__(self,started_wall,timeout_s=30.):
        if not math.isfinite(started_wall) or not math.isfinite(timeout_s) or timeout_s<=0:
            raise ValueError('invalid zero-command budget')
        self.timeout_s=timeout_s
        self.pause_deadline=started_wall+timeout_s

    def reason(self,state,wall,state_wall):
        if not math.isfinite(wall) or not 0<=wall-state_wall<=1.:
            return 'stale supervisor state'
        if state in _MOTION_PERMITTED_STATES:
            self.pause_deadline=None
            return None
        if state in ('WAIT_COMMAND','RECOVERY_DWELL'):
            if self.pause_deadline is None:
                self.pause_deadline=wall+self.timeout_s
            if wall<self.pause_deadline:
                return None
            return f'healthily stopped supervisor state {state!r} exceeded pause budget'
        return _goal_interlock_reason(state) or 'unconfirmed supervisor state'


def _cancel_goal_evidence(handle, result_future, spin_until, deadline, *, canceled_status, terminal_statuses):
    """Cancel one exact UUID and wait for its terminal action result.

    CancelGoal acknowledgement alone is not evidence that the controller has
    stopped. A terminal result is necessary, but physical stop is a separate
    supervisor check. This helper never permits motion or restarts a process.
    """
    goal_id = bytes(handle.goal_id.uuid)
    evidence = {"goal_id": goal_id.hex(), "cancel_acknowledged": False,
                "terminal_confirmed": False, "cancel_confirmed": False}
    try:
        if not result_future.done():
            future = handle.cancel_goal_async()
            if spin_until(future.done, deadline):
                reply = future.result()
                evidence["cancel_return_code"] = int(reply.return_code)
                evidence["cancel_acknowledged"] = (
                    reply.return_code == 0 and
                    any(bytes(g.goal_id.uuid) == goal_id for g in reply.goals_canceling))
    except Exception as exc:
        evidence["cancel_error"] = str(exc)
    try:
        if spin_until(result_future.done, deadline):
            status = int(result_future.result().status)
            evidence["terminal_status"] = status
            evidence["terminal_confirmed"] = status in terminal_statuses
            evidence["cancel_confirmed"] = evidence["cancel_acknowledged"] and status == canceled_status
    except Exception as exc:
        evidence["result_error"] = str(exc)
    return evidence


def _startup_inputs_ready(readiness):
    """Only real estimated map/TF and a running simulation can enable Nav2."""
    return bool(readiness["map_ready"] and readiness["tf"] and readiness["odom_tf"]
                and readiness["clock_ns"] > 0 and readiness["fault_relay"] > 0)


def _supervisor_inputs_ready(readiness):
    """Do not issue the first goal until the command authority is healthy."""
    return bool(readiness.get("supervisor_state") in
                ("WAIT_COMMAND", "RUN", "SLOW", "RECOVERY_DWELL") and
                readiness.get("supervisor_state_fresh") and
                readiness.get("health_scan_ok") and
                readiness.get("health_sensor_ok") and
                readiness.get("health_map_ok"))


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
    from nav_msgs.msg import OccupancyGrid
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
    args = p.parse_args()
    if args.deadline is None:
        args.deadline = (90. if args.smoke else 360.) if args.scene == "indoor" else 240.
    if not math.isfinite(args.deadline) or args.deadline <= 0:
        p.error("--deadline must be positive and finite")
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
    startup_health_since = None
    state = "UNKNOWN"
    state_wall = -math.inf
    health = {}

    def grid(m):
        nonlocal map_ready
        map_ready = bool(m.data) and any(x == 0 for x in m.data)

    def supervisor(m):
        nonlocal state, state_wall
        state = m.data
        state_wall = time.monotonic()

    def health_telemetry(m):
        try:
            parsed = json.loads(m.data)
            if isinstance(parsed, dict):
                health.clear()
                health.update(parsed)
        except (TypeError, ValueError, json.JSONDecodeError):
            health.clear()

    node.create_subscription(OccupancyGrid, "/map", grid,
                             QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL))
    node.create_subscription(String, "/mission/supervisor_state", supervisor, 10)
    node.create_subscription(String, "/mission/health_telemetry", health_telemetry, 10)
    result = {"interactive": args.interactive, "goal_count": 0 if args.interactive else len(goals),
              "goals": [], "mission_started": False, "confirmatory": False,
              "recovery_required": False, "recovery_attempts": 0}
    result["scene"] = args.scene
    active = None
    active_result = None
    mission_aborted = False

    def now():
        return node.get_clock().now().nanoseconds

    def spin_until(test, wall_end, sim_end=None):
        while rclpy.ok() and time.monotonic() < wall_end and (sim_end is None or now() < sim_end):
            if test():
                return True
            rclpy.spin_once(node, timeout_sec=.1)
        return False

    def cancel_active(handle, future, seconds=10.):
        return _cancel_goal_evidence(
            handle, future, spin_until, time.monotonic()+seconds,
            canceled_status=GoalStatus.STATUS_CANCELED,
            terminal_statuses=(GoalStatus.STATUS_CANCELED, GoalStatus.STATUS_SUCCEEDED,
                               GoalStatus.STATUS_ABORTED))


    origin = None

    def ready():
        nonlocal origin, startup_health_since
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
                transform = buffer.lookup_transform(frame, "base_link", Time()).transform
                last_readiness[key] = True
                last_readiness.pop(key + "_error", None)
                if frame == "map":
                    origin = transform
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
                              lifecycle_states=lifecycle_states.copy(),
                              supervisor_state=state,
                              supervisor_state_fresh=(state != "UNKNOWN" and
                                                      0 <= wall-state_wall <= 1.),
                              health_scan_ok=health.get("scan_ok", False),
                              health_sensor_ok=health.get("sensor_ok", False),
                              health_map_ok=health.get("map_ok", False))
        ready_now = bool(inputs_ready and active_fresh and last_readiness["action_server"]
                         and _supervisor_inputs_ready(last_readiness))
        if not ready_now:
            startup_health_since = None
            return False
        # A single healthy telemetry sample is not enough to start motion:
        # OpenVINS and RTAB-Map must remain jointly healthy for a bounded
        # wall-clock window so Nav2 cannot launch its first goal during
        # estimator initialization.
        if startup_health_since is None:
            startup_health_since = wall
            return False
        return wall - startup_health_since >= 5.0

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
                done = active.get_result_async()
                active_result = done
                entry["goal_id"] = bytes(active.goal_id.uuid).hex()
                startup_interlock=_GoalStartupInterlock(time.monotonic())
                replan_after_recovery = False
                while (rclpy.ok() and not done.done() and time.monotonic() < wall_end
                       and now() < sim_end):
                    observed_state = state
                    reason = startup_interlock.reason(observed_state,time.monotonic(),state_wall)
                    if reason is not None:
                        cancellation = cancel_active(active, done)
                        entry.update(status="cancelled_by_supervisor" if cancellation["cancel_confirmed"] else "cancel_not_confirmed",
                                     supervisor_state=observed_state, interlock_reason=reason, end_ns=now(),
                                     cancellation=cancellation)
                        result.update(recovery_required=True, recovery_reason=reason,
                                      recovery_supervisor_state=observed_state, error=reason,
                                      recovery_cancel_confirmed=cancellation["cancel_confirmed"])
                        if cancellation["terminal_confirmed"]:
                            active = None
                            active_result = None
                        if _can_replan_after_interlock(observed_state, cancellation):
                            # Keep the robot stopped while the causal health
                            # gate recovers.  WAIT_COMMAND is valid here
                            # because no new goal has been sent; RECOVERY_DWELL
                            # is intentionally excluded so we do not replan
                            # repeatedly inside the same dwell interval.
                            # OpenVINS/Gazebo can run slower than real time in
                            # a constrained CI container. Keep the robot stopped
                            # while allowing enough wall time for health recovery.
                            recovery_deadline = min(wall_end, time.monotonic()+120.)
                            recovered = spin_until(
                                lambda: state in _RECOVERY_READY_STATES,
                                recovery_deadline, sim_end)
                            if recovered:
                                result["recovery_attempts"] += 1
                                entry["recovery_ready_state"] = state
                                entry["recovery_ready_ns"] = now()
                                active = None
                                active_result = None
                                result.pop("error", None)
                                # Re-send the same map-frame goal.  The old
                                # goal is never resumed after cancellation.
                                replan_after_recovery = True
                                break
                        mission_aborted = True
                        break
                    rclpy.spin_once(node, timeout_sec=.1)
                if mission_aborted:
                    break
                if replan_after_recovery:
                    # This continue belongs to the bounded goal-attempt loop,
                    # not the action-monitoring loop above.
                    continue
                if not done.done():
                    cancellation = cancel_active(active, done)
                    entry.update(status="deadline", cancellation=cancellation, end_ns=now())
                    if cancellation["terminal_confirmed"]:
                        active = None
                        active_result = None
                    else:
                        raise RuntimeError("deadline cancellation did not reach a terminal result")
                    break
                reply = done.result()
                active = None
                active_result = None
                entry.update(status=int(reply.status), end_ns=now())
                if reply.status == GoalStatus.STATUS_SUCCEEDED:
                    record["succeeded"] = True
                    break
                # Automatic replanning after failure; supervisor retains motion authority.
                if not spin_until(lambda: state in ("RUN","SLOW","INDEPENDENT_STOP"),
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
                if active_result is None:
                    active_result = active.get_result_async()
                result["cleanup_cancellation"] = cancel_active(active, active_result, seconds=5.)
                if not result["cleanup_cancellation"]["terminal_confirmed"]:
                    result.setdefault("error", "active Nav2 goal lacked terminal cancellation evidence")
            except Exception as exc:
                result.setdefault("error", f"cleanup cancellation: {exc}")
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

