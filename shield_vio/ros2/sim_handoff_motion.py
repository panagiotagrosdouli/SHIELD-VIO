"""Bounded simulator-only drive after causal epoch gate; no truth subscription."""
import argparse
import csv
import json
import math
import time
from pathlib import Path
from scripts.evaluate_moving_vio_handoff import gate_with_diagnostics, stamp
from scripts.evaluate_saved_map_relocalization import rows
from scripts.bootstrap_zupt_evidence import cutoff_from_log, ready as bootstrap_ready


def clear_front(scan):
    samples=[r for i,r in enumerate(scan.ranges) if abs(scan.angle_min+i*scan.angle_increment)<=.65]
    if len(samples)<3 or not math.isfinite(scan.range_max) or scan.range_max<.8:
        return False
    return all((r==math.inf) or (math.isfinite(r) and max(.8,scan.range_min)<=r<=scan.range_max) for r in samples)


def main():
    import rclpy
    from geometry_msgs.msg import Twist
    from rosgraph_msgs.msg import Clock
    from sensor_msgs.msg import LaserScan
    from rclpy.qos import qos_profile_sensor_data
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--graph',type=Path,required=True); p.add_argument('--trial',type=Path,required=True)
    p.add_argument('--require-bootstrap-cutoff',action='store_true')
    p.add_argument('--verify-live-stop',action='store_true')
    a=p.parse_args(); t=a.trial
    # This node is only instantiated by the isolated headless simulation runner.
    import os
    if os.environ.get('SHIELD_SIM_HANDOFF')!='1' or os.environ.get('ROS_DOMAIN_ID')!='90':
        raise SystemExit('isolated simulation only')
    graph=rows(a.graph); prior=rows(t/'prior_vio.csv')
    rclpy.init(); node=rclpy.create_node('sim_handoff_motion')
    pub=node.create_publisher(Twist,'/shield_lab/gz_cmd_vel',10)
    now=scan_ns=None; clock_wall=scan_wall=0.; clear=False; started=None; frozen=None
    def clock(m):
        nonlocal now,clock_wall
        new=m.clock.sec*10**9+m.clock.nanosec
        if now is None or new>now: clock_wall=time.monotonic()
        now=new
    def scan(m):
        nonlocal clear,scan_ns,scan_wall
        scan_ns=m.header.stamp.sec*10**9+m.header.stamp.nanosec; scan_wall=time.monotonic(); clear=clear_front(m)
    node.create_subscription(Clock,'/clock',clock,qos_profile_sensor_data)
    node.create_subscription(LaserScan,'/shield_lab/scan',scan,qos_profile_sensor_data)
    receipt={'status':'no_authorization','simulation_only':True,'bootstrap_required':a.require_bootstrap_cutoff}
    cutoff=None
    deadline=time.monotonic()+80
    try:
        with (t/'motion_commands.csv').open('x',newline='') as f:
            log=csv.writer(f); log.writerow(['timestamp_ns','linear_x','reason']); f.flush()
            while rclpy.ok() and time.monotonic()<deadline:
                rclpy.spin_once(node,timeout_sec=.05)
                wall=time.monotonic(); result=None; diagnostic={}
                try:
                    fresh=rows(t/'fresh_vio.csv'); maps=rows(t/'poses.csv'); events=rows(t/'events.csv')
                    if now is not None:
                        # Ignore data newer than latest received clock; reproduce exact causal cutoff.
                        fresh=[r for r in fresh if stamp(r)<now]; maps=[r for r in maps if stamp(r)<now]; events=[r for r in events if stamp(r)<now]
                    result,gate_detail=gate_with_diagnostics(graph,events,maps,prior,fresh)
                    if a.require_bootstrap_cutoff and cutoff is None:
                        cutoff=cutoff_from_log((t/'fresh_openvins.log').read_text(errors='replace'))
                    bootstrap_ok=not a.require_bootstrap_cutoff or bootstrap_ready(cutoff,maps,fresh,now)
                    diagnostic={**gate_detail,'bootstrap_cutoff_ns':cutoff,'bootstrap_ready':bootstrap_ok,'gate_passed':result is not None,'last_vio_ns':stamp(fresh[-1]) if fresh else None,'last_map_ns':stamp(maps[-1]) if maps else None,'last_pair_ns':result['last_pair_ns'] if result else None}
                    valid=(bootstrap_ok and result is not None and now is not None and 0<=now-result['last_pair_ns']<=2_000_000_000 and 0<=now-stamp(fresh[-1])<=500_000_000)
                except (OSError,ValueError,KeyError,TypeError) as exc:
                    valid=False; diagnostic={'read_error':str(exc)}
                safe=(valid and clear and scan_ns is not None and 0<=now-scan_ns<=500_000_000 and wall-clock_wall<.5 and wall-scan_wall<.5)
                cmd=Twist(); reason='waiting'
                if started is not None:
                    if not safe or result['anchor_ns']!=frozen['anchor_ns'] or result['map_from_vio']!=frozen['map_from_vio'] or now<started:
                        receipt.update(status='interlock_stop',stop_ns=now,interlock={**diagnostic,'scan_clear':clear,'scan_ns':scan_ns,'clock_wall_age_s':wall-clock_wall,'scan_wall_age_s':wall-scan_wall,'estimate_valid':valid}); reason='interlock_stop'
                    elif now-started>=5_000_000_000:
                        receipt.update(status='completed',stop_ns=now); reason='completed'
                    else:
                        cmd.linear.x=.08; reason='bounded_motion'
                elif safe and pub.get_subscription_count()>0:
                    frozen=result; started=now; receipt.update(bootstrap_cutoff_ns=cutoff,start_ns=now,anchor_ns=result['anchor_ns'],map_from_vio=result['map_from_vio'],status='moving')
                    cmd.linear.x=.08; reason='bounded_motion'
                pub.publish(cmd); log.writerow([now,cmd.linear.x,reason]); f.flush()
                if reason in ('completed','interlock_stop'):
                    break
                time.sleep(.05)
        if a.verify_live_stop:
            from shield_vio.ros2.live_stop_monitor import observe_live_stop
            stop=receipt.get('stop_ns')
            if isinstance(stop,int):
                stop_report=observe_live_stop(node,pub,stop,lambda:(now,clock_wall))
            else:
                stop_report={'confirmed':False,'motion_authorized':False,'reason':'no bounded stop event'}
            (t/'live_stop_report.json').write_text(json.dumps(stop_report,indent=2)+'\n')
            print(json.dumps(stop_report,indent=2),flush=True)
    finally:
        for _ in range(10):
            pub.publish(Twist()); time.sleep(.05)
        if receipt['status']=='moving': receipt.update(status='timeout',stop_ns=now)
        (t/'motion_receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
        node.destroy_node(); rclpy.try_shutdown()
    # Always collect evaluator evidence, including denied/aborted runs.


if __name__=='__main__':
    main()
