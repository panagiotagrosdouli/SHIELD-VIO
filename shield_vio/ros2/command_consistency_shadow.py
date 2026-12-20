"""Read-only live command/odometry consistency observer (simulator research)."""
import argparse
import bisect
from collections import Counter, deque
import csv
import json
import math
from pathlib import Path
import time

from shield_vio.ros2.recovery_contract import compose, inverse, wrap

SECOND=1_000_000_000
MAX_GAP=100_000_000
WINDOWS=(1,3,5)


def increment(v,w,dt):
    angle=w*dt
    if abs(w)<1e-9:
        return v*dt,0.,angle
    return v*math.sin(angle)/w,v*(1-math.cos(angle))/w,angle


class CommandConsistencyShadow:
    """Only callbacks received so far are used; no truth or actuator authority."""
    def __init__(self):
        self.commands=deque(maxlen=2048)
        self.odom=deque(maxlen=2048)
        self.counts=Counter()
        self.last_wall=-math.inf

    def _wall(self,wall):
        if not math.isfinite(wall) or wall<self.last_wall:
            self.counts['invalid_wall']+=1
            return False
        self.last_wall=wall
        return True

    def _reset(self):
        self.commands.clear()
        self.odom.clear()
        self.counts['epoch_resets']+=1

    def observe_command(self,t,v,w,wall):
        if not self._wall(wall) or not isinstance(t,int) or t<0 or not all(math.isfinite(x) for x in (v,w)):
            self.counts['invalid_commands']+=1
            return
        if self.commands and t<self.commands[-1][0]:
            self._reset()
        if self.commands and t==self.commands[-1][0]:
            self.commands.pop()
        self.commands.append((t,v,w,wall))
        self.counts['command_callbacks']+=1

    def _integrate(self,a,b,wall):
        commands=list(self.commands)
        stamps=[c[0] for c in commands]
        i=bisect.bisect_right(stamps,a)-1
        tail=bisect.bisect_right(stamps,b)-1
        if i<0 or tail<0 or wall-commands[tail][3]>.5:
            return None
        cursor=a
        out=(0.,0.,0.)
        while cursor<b:
            t,v,w,_=commands[i]
            end=min(b,stamps[i+1] if i+1<len(stamps) else b)
            if end-t>MAX_GAP:
                return None
            out=compose(out,increment(v,w,(end-cursor)/SECOND))
            cursor=end
            i+=1
        return out

    def observe_odom(self,t,pose,wall):
        if (not self._wall(wall) or not isinstance(t,int) or t<0 or len(pose)!=3
                or not all(math.isfinite(x) for x in pose)):
            self.counts['invalid_odom']+=1
            return []
        if self.odom and t<self.odom[-1][0]:
            # Out-of-order odometry is not evidence of a simulator clock reset.
            self.counts['out_of_order_odom']+=1
            return []
        if self.odom and t==self.odom[-1][0]:
            self.counts['duplicate_odom']+=1
            return []
        self.odom.append((t,tuple(pose)))
        self.counts['odom_callbacks']+=1
        while len(self.odom)>1 and self.odom[1][0]<t-6*SECOND:
            self.odom.popleft()
        stamps=[x[0] for x in self.odom]
        out=[]
        for window in WINDOWS:
            target=t-window*SECOND
            # Earlier-or-equal history only; do not use a later anchor.
            idx=bisect.bisect_right(stamps,target)-1
            if idx<0 or target-stamps[idx]>50_000_000:
                self.counts[f'window_{window}_missing_odom']+=1
                continue
            a,prior=self.odom[idx]
            expected=self._integrate(a,t,wall)
            if expected is None:
                self.counts[f'window_{window}_missing_command']+=1
                continue
            observed=compose(inverse(prior),pose)
            out.append(dict(stamp_ns=t,anchor_ns=a,arrival_wall_s=wall,window_s=window,
                            duration_s=(t-a)/SECOND,command_dx_m=expected[0],command_dy_m=expected[1],
                            odom_dx_m=observed[0],odom_dy_m=observed[1],
                            residual_m=math.hypot(expected[0]-observed[0],expected[1]-observed[1]),
                            yaw_residual_deg=abs(math.degrees(wrap(expected[2]-observed[2])))))
            self.counts[f'window_{window}_supported']+=1
        return out


def main():
    import rclpy
    from nav_msgs.msg import Odometry
    from std_msgs.msg import String
    from rclpy.executors import ExternalShutdownException
    from rclpy.qos import qos_profile_sensor_data

    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output',type=Path,required=True)
    args=p.parse_args()
    args.output.mkdir(parents=True,exist_ok=True)
    rclpy.init()
    node=rclpy.create_node('shield_command_consistency_shadow')
    shadow=CommandConsistencyShadow()
    maxima={}
    fields=['stamp_ns','anchor_ns','arrival_wall_s','window_s','duration_s','command_dx_m',
            'command_dy_m','odom_dx_m','odom_dy_m','residual_m','yaw_residual_deg']
    stream=(args.output/'live_command_consistency.csv').open('w',newline='')
    writer=csv.DictWriter(stream,fieldnames=fields)
    writer.writeheader()

    def command(msg):
        try:
            d=json.loads(msg.data)
            shadow.observe_command(d['stamp_ns'],float(d['applied_v']),float(d['applied_w']),time.monotonic())
        except (ValueError,TypeError,KeyError):
            shadow.counts['malformed_telemetry']+=1

    def odom(msg):
        p,q=msg.pose.pose.position,msg.pose.pose.orientation
        if msg.header.frame_id!='odom' or msg.child_frame_id!='base_link':
            shadow.counts['invalid_frames']+=1
            return
        norm=math.sqrt(q.x*q.x+q.y*q.y+q.z*q.z+q.w*q.w)
        if not math.isfinite(norm) or abs(norm-1)>.001:
            shadow.counts['invalid_quaternion']+=1
            return
        yaw=math.atan2(2*(q.w*q.z+q.x*q.y),1-2*(q.y*q.y+q.z*q.z))
        t=msg.header.stamp.sec*SECOND+msg.header.stamp.nanosec
        for row in shadow.observe_odom(t,(p.x,p.y,yaw),time.monotonic()):
            writer.writerow(row)
            k=str(row['window_s'])
            maxima[k]=max(maxima.get(k,0.),row['residual_m'])
        stream.flush()

    node.create_subscription(String,'/mission/health_telemetry',command,10)
    node.create_subscription(Odometry,'/mission/odom',odom,qos_profile_sensor_data)
    try:
        rclpy.spin(node)
    except (KeyboardInterrupt,ExternalShutdownException):
        pass
    finally:
        stream.close()
        report={'diagnostic_only':True,'motion_authorized':False,'truth_used':False,
                'command_is_not_actuator_measurement':True,'counts':dict(shadow.counts),
                'max_residual_m':maxima,'supported':shadow.counts['window_1_supported']>=3}
        (args.output/'live_command_consistency.json').write_text(json.dumps(report,indent=2)+'\n')
        node.destroy_node()
        rclpy.try_shutdown()


if __name__=='__main__':
    main()
