"""Simulator-only one-shot Nav2 lifecycle startup after explicit discovery.

No goals or motion commands are sent. A failed or ambiguous startup is fatal;
do not retry a potentially partially activated manager in the same graph.
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

REQUIRED=("controller_server","planner_server","bt_navigator","behavior_server",
          "velocity_smoother","collision_monitor")
DISCOVERY_DWELL_S=2.


def discovery_ready(states, services):
    """All required nodes explicitly unconfigured and both services discovered."""
    return all(states.get(n)==1 and services.get(n,False) for n in REQUIRED)


def active_ready(states):
    return all(states.get(n)==3 for n in REQUIRED)


def main():
    import rclpy
    from lifecycle_msgs.srv import GetState, ChangeState
    from nav2_msgs.srv import ManageLifecycleNodes

    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--timeout",type=float,default=120.)
    a=p.parse_args()
    if not 0<a.timeout<=300:
        p.error("timeout must be in (0,300] wall seconds")
    rclpy.init()
    node=rclpy.create_node("mission_lifecycle_start")
    manager=node.create_client(ManageLifecycleNodes,"/lifecycle_manager_navigation/manage_nodes")
    gets={n:node.create_client(GetState,f"/{n}/get_state") for n in REQUIRED}
    changes={n:node.create_client(ChangeState,f"/{n}/change_state") for n in REQUIRED}
    deadline=time.monotonic()+a.timeout
    report={"passed":False,"startup_requests":0,"manager_success":False,
            "states_before":{},"states_after":{},"confirmatory":False,
            "motion_commands_sent":False}
    def wait(future,until):
        while rclpy.ok() and not future.done() and time.monotonic()<until:
            rclpy.spin_once(node,timeout_sec=.1)
        if not future.done():
            raise TimeoutError("lifecycle service response timed out")
        response=future.result()
        if response is None:
            raise RuntimeError("empty lifecycle response")
        return response

    def snapshot():
        if not all(c.service_is_ready() for c in gets.values()):
            return {}
        futures={n:c.call_async(GetState.Request()) for n,c in gets.items()}
        end=min(deadline,time.monotonic()+5.)
        return {n:wait(f,end).current_state.id for n,f in futures.items()}

    try:
        stable=None
        while rclpy.ok() and time.monotonic()<deadline:
            services={n:gets[n].service_is_ready() and changes[n].service_is_ready() for n in REQUIRED}
            report["services"]=services
            if manager.service_is_ready() and all(services.values()):
                states=snapshot()
                report["states_before"]=states
                if any(v!=1 for v in states.values()):
                    raise RuntimeError("unexpected pre-start lifecycle state")
                if discovery_ready(states,services):
                    now=time.monotonic()
                    if stable is None:
                        stable=now
                    if now-stable>=DISCOVERY_DWELL_S:
                        break
                else:
                    stable=None
            else:
                stable=None
            rclpy.spin_once(node,timeout_sec=.2)
        else:
            raise TimeoutError("lifecycle discovery deadline")
        req=ManageLifecycleNodes.Request()
        req.command=ManageLifecycleNodes.Request.STARTUP
        report["startup_requests"]=1
        response=wait(manager.call_async(req),deadline)
        report["manager_success"]=bool(response.success)
        if not response.success:
            raise RuntimeError("Nav2 manager rejected STARTUP")
        report["states_after"]=snapshot()
        if not active_ready(report["states_after"]):
            raise RuntimeError("manager success but required nodes not active")
        report["passed"]=True
    except Exception as exc:
        report["error"]=str(exc)
    finally:
        a.output.parent.mkdir(parents=True,exist_ok=True)
        a.output.write_text(json.dumps(report,indent=2)+"\n")
        print(json.dumps(report,indent=2),flush=True)
        node.destroy_node()
        rclpy.try_shutdown()
    if not report["passed"]:
        raise SystemExit(1)


if __name__=="__main__":
    main()
