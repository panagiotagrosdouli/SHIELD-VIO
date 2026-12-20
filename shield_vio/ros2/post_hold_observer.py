"""Read-only post-cancel observation of camera restoration; never resumes motion."""
import argparse
import csv
import json
import math
import os
from pathlib import Path
import time

SECOND=1_000_000_000


class HoldObserver:
    """Track healthy contiguous telemetry and zero command echoes."""
    def __init__(self):
        self.last_health=-1
        self.last_echo_wall=None
        self.healthy_since=None
        self.nonzero=False
        self.echoes=0
        self.health_samples=0
        self.last_health_wall=None

    def echo(self,values,wall):
        self.echoes+=1
        if not math.isfinite(wall) or any(not math.isfinite(v) or abs(v)>1e-9 for v in values):
            self.nonzero=True
        self.last_echo_wall=wall

    def health(self,d,wall):
        t=d['stamp_ns']
        if not isinstance(t,int) or t<=self.last_health or not math.isfinite(wall):
            return False
        if t-self.last_health>500_000_000:
            self.healthy_since=None
        self.last_health=t
        self.last_health_wall=wall
        self.health_samples+=1
        if any(not math.isfinite(d[k]) or abs(d[k])>1e-9 for k in ('applied_v','applied_w')):
            self.nonzero=True
        good=(d['sensor_ok'] is True and d['map_ok'] is True and d['scan_ok'] is True
              and isinstance(d['heuristic_score'],(int,float)) and math.isfinite(d['heuristic_score'])
              and d['heuristic_score']<.8)
        if not good:
            self.healthy_since=None
        elif self.healthy_since is None:
            self.healthy_since=t
        return good

    def ready(self,now,wall,restored_after):
        return bool(not self.nonzero and self.echoes>=20 and self.last_echo_wall is not None
                    and 0<=wall-self.last_echo_wall<=.5 and self.last_health_wall is not None
                    and 0<=wall-self.last_health_wall<=.5 and 0<=now-self.last_health<=500_000_000
                    and self.healthy_since is not None and self.last_health-max(self.healthy_since,restored_after)>=2*SECOND)


def blackout_cancel(mission):
    if (mission.get('recovery_supervisor_state')!='HOLD_RELOCALIZE'
            or mission.get('recovery_cancel_confirmed') is not True
            or mission.get('mission_complete') is not False):
        return False
    return 25*SECOND<=mission.get('end_ns',-1)-mission.get('start_ns',0)<30*SECOND


def main():
    import rclpy
    from rclpy.parameter import Parameter
    from rclpy.qos import qos_profile_sensor_data
    from geometry_msgs.msg import Twist
    from std_msgs.msg import String

    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--mission',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args()
    if os.environ.get('ROS_DOMAIN_ID')!='83' or os.environ.get('SHIELD_POST_HOLD_OBSERVE')!='1':
        raise SystemExit('isolated opt-in simulator only')
    mission=json.loads(a.mission.read_text())
    a.output.mkdir(parents=True,exist_ok=True)
    report={'passed':False,'diagnostic_only':True,'motion_authorized':False,'truth_used':False,
            'original_mission_complete':mission['mission_complete']}
    if not blackout_cancel(mission):
        report['reason']='no confirmed cancellation during camera blackout interval'
        (a.output/'post_hold_report.json').write_text(json.dumps(report,indent=2)+'\n')
        raise SystemExit(1)
    rclpy.init()
    node=rclpy.create_node('shield_post_hold_observer',parameter_overrides=[Parameter('use_sim_time',value=True)])
    observer=HoldObserver()
    begin=node.get_clock().now().nanoseconds
    restored_after=mission['start_ns']+30*SECOND
    with (a.output/'post_hold_trace.csv').open('w',newline='') as stream:
        writer=csv.writer(stream)
        writer.writerow(['kind','sim_ns','wall_s','zero','healthy','visual_features'])

        def command(msg):
            wall=time.monotonic()
            vals=(msg.linear.x,msg.linear.y,msg.linear.z,msg.angular.x,msg.angular.y,msg.angular.z)
            observer.echo(vals,wall)
            writer.writerow(['command',node.get_clock().now().nanoseconds,wall,int(all(v==0 for v in vals)),'',''])

        def telemetry(msg):
            try:
                d=json.loads(msg.data)
                wall=time.monotonic()
                good=observer.health(d,wall)
                writer.writerow(['health',d['stamp_ns'],wall,int(d['applied_v']==0 and d['applied_w']==0),
                                 int(good),d['visual_features']])
            except (TypeError,KeyError,ValueError):
                return

        node.create_subscription(Twist,'/shield_lab/gz_cmd_vel',command,qos_profile_sensor_data)
        node.create_subscription(String,'/mission/health_telemetry',telemetry,10)
        deadline=time.monotonic()+80
        reason='post-blackout healthy observation deadline'
        while rclpy.ok() and time.monotonic()<deadline:
            rclpy.spin_once(node,timeout_sec=.05)
            now=node.get_clock().now().nanoseconds
            if begin==0 and now>0:
                begin=now
            wall=time.monotonic()
            if observer.nonzero:
                reason='nonzero or invalid applied command during hold'
                break
            pubs=node.get_publishers_info_by_topic('/shield_lab/gz_cmd_vel')
            owner=len(pubs)==1 and pubs[0].node_name=='mission_supervisor'
            if owner and observer.ready(now,wall,restored_after):
                report['passed']=True
                reason=None
                break
        report.update(reason=reason,observation_start_ns=begin,observation_end_ns=node.get_clock().now().nanoseconds,
                      command_echo_samples=observer.echoes,health_samples=observer.health_samples,
                      nonzero_observed=observer.nonzero,healthy_since_ns=observer.healthy_since,
                      last_health_ns=observer.last_health,command_echo_not_actuator_ack=True)
    (a.output/'post_hold_report.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))
    node.destroy_node()
    rclpy.try_shutdown()
    raise SystemExit(0 if report['passed'] else 1)


if __name__=='__main__':
    main()
