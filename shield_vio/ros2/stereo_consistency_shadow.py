"""Read-only, arrival-ordered comparison of separate stereo and VIO odometry."""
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
WINDOWS=(1,3,5)
MAX_PAIR_NS=50_000_000
MAX_GAP_NS=250_000_000
MAX_WALL=.5


class StereoConsistencyShadow:
    """Only received observations; loss or a support gap breaks continuity."""
    def __init__(self):
        self.vio=deque(maxlen=400)
        self.pending={}
        self.history=deque(maxlen=400)
        self.last_wall=-math.inf
        self.last_stereo=-1
        self.counts=Counter()

    def _time(self,t,wall):
        if not isinstance(t,int) or t<0 or not math.isfinite(wall) or wall<self.last_wall:
            self.counts['invalid_time']+=1
            return False
        self.last_wall=wall
        return True

    def _break(self):
        self.history.clear()
        self.counts['continuity_breaks']+=1

    def vio_pose(self,t,pose,wall):
        if not self._time(t,wall) or len(pose)!=3 or not all(math.isfinite(x) for x in pose):
            self.counts['invalid_vio']+=1
            return []
        if self.vio and t<=self.vio[-1][0]:
            self.counts['duplicate_or_old_vio']+=1
            return []
        self.vio.append((t,tuple(pose),wall))
        self.counts['vio_callbacks']+=1
        return self._drain(wall)

    def stereo_pose(self,t,pose,wall):
        if not self._time(t,wall) or len(pose)!=3 or not all(math.isfinite(x) for x in pose):
            self.counts['invalid_stereo']+=1
            return []
        if t<=self.last_stereo:
            self.counts['old_stereo']+=1
            return []
        item=self.pending.setdefault(t,{'wall':wall})
        if 'pose' in item:
            self.counts['duplicate_stereo']+=1
            return []
        item['pose']=tuple(pose)
        self.counts['stereo_callbacks']+=1
        return self._drain(wall)

    def stereo_quality(self,t,lost,inliers,wall):
        if not self._time(t,wall):
            return []
        if t<=self.last_stereo:
            self.counts['old_quality']+=1
            return []
        item=self.pending.setdefault(t,{'wall':wall})
        if 'valid' in item:
            self.counts['duplicate_quality']+=1
            return []
        item['valid']=not lost and inliers>0
        self.counts['quality_callbacks']+=1
        return self._drain(wall)

    def _drain(self,wall):
        out=[]
        # Process known pending observations in timestamp order.
        for t in sorted(self.pending):
            item=self.pending[t]
            complete='pose' in item and 'valid' in item
            expired=wall-item['wall']>MAX_WALL or len(self.pending)>100
            if item.get('valid') is False or expired:
                self.counts['lost_or_unsupported_stereo']+=1
                self.last_stereo=t
                del self.pending[t]
                self._break()
                continue
            if not complete or not self.vio or self.vio[-1][0]<t:
                break
            self.last_stereo=t
            del self.pending[t]
            stamps=[x[0] for x in self.vio]
            k=bisect.bisect_right(stamps,t)-1
            if k<0 or t-stamps[k]>MAX_PAIR_NS or wall-self.vio[k][2]>MAX_WALL:
                self.counts['unmatched_vio']+=1
                self._break()
                continue
            vtime,vpose,_=self.vio[k]
            if self.history and (t-self.history[-1][0]>MAX_GAP_NS
                                 or vtime<=self.history[-1][1]
                                 or vtime-self.history[-1][1]>MAX_GAP_NS):
                self._break()
            self.history.append((t,vtime,vpose,item['pose']))
            self.counts['matched_pairs']+=1
            times=[x[0] for x in self.history]
            for w in WINDOWS:
                target=t-w*SECOND
                i=bisect.bisect_right(times,target)-1
                if i<0 or target-times[i]>100_000_000:
                    self.counts[f'window_{w}_missing']+=1
                    continue
                a,va,v0,s0=self.history[i]
                vd=compose(inverse(v0),vpose)
                sd=compose(inverse(s0),item['pose'])
                out.append(dict(stamp_ns=t,anchor_ns=a,vio_stamp_ns=vtime,vio_anchor_ns=va,
                                arrival_wall_s=wall,window_s=w,vio_dx_m=vd[0],vio_dy_m=vd[1],
                                stereo_dx_m=sd[0],stereo_dy_m=sd[1],
                                residual_m=math.dist(vd[:2],sd[:2]),
                                yaw_residual_deg=abs(math.degrees(wrap(vd[2]-sd[2])))))
                self.counts[f'window_{w}_supported']+=1
        return out


def main():
    import rclpy
    from nav_msgs.msg import Odometry
    from rtabmap_msgs.msg import OdomInfo
    from rclpy.executors import ExternalShutdownException
    from rclpy.qos import qos_profile_sensor_data

    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output',type=Path,required=True)
    args=p.parse_args()
    args.output.mkdir(parents=True,exist_ok=True)
    rclpy.init()
    node=rclpy.create_node('shield_stereo_consistency_shadow')
    shadow=StereoConsistencyShadow()
    maxima={}
    fields=['stamp_ns','anchor_ns','vio_stamp_ns','vio_anchor_ns','arrival_wall_s','window_s',
            'vio_dx_m','vio_dy_m','stereo_dx_m','stereo_dy_m','residual_m','yaw_residual_deg']
    stream=(args.output/'live_stereo_consistency.csv').open('w',newline='')
    writer=csv.DictWriter(stream,fieldnames=fields)
    writer.writeheader()

    def emit(records):
        for row in records:
            writer.writerow(row)
            k=str(row['window_s'])
            maxima[k]=max(maxima.get(k,0.),row['residual_m'])
        if records:
            stream.flush()

    def stamp(msg):
        return msg.header.stamp.sec*SECOND+msg.header.stamp.nanosec

    def pose(msg,stereo):
        expected='shield_shadow_stereo_odom' if stereo else 'odom'
        if msg.header.frame_id!=expected or msg.child_frame_id!='base_link':
            shadow.counts['invalid_frames']+=1
            return
        p,q=msg.pose.pose.position,msg.pose.pose.orientation
        norm=math.sqrt(q.x*q.x+q.y*q.y+q.z*q.z+q.w*q.w)
        covariance=msg.pose.covariance
        if (not math.isfinite(norm) or abs(norm-1)>.001
                or not all(math.isfinite(x) for x in covariance)
                or any(covariance[i*7]<0 for i in range(6))):
            shadow.counts['invalid_pose_or_covariance']+=1
            return
        yaw=math.atan2(2*(q.w*q.z+q.x*q.y),1-2*(q.y*q.y+q.z*q.z))
        fn=shadow.stereo_pose if stereo else shadow.vio_pose
        emit(fn(stamp(msg),(p.x,p.y,yaw),time.monotonic()))

    def quality(msg):
        emit(shadow.stereo_quality(stamp(msg),msg.lost,msg.inliers,time.monotonic()))

    node.create_subscription(Odometry,'/mission/odom',lambda m:pose(m,False),qos_profile_sensor_data)
    node.create_subscription(Odometry,'/shield_shadow/odom',lambda m:pose(m,True),qos_profile_sensor_data)
    node.create_subscription(OdomInfo,'/shield_shadow/odom_info',quality,qos_profile_sensor_data)
    try:
        rclpy.spin(node)
    except (KeyboardInterrupt,ExternalShutdownException):
        pass
    finally:
        stream.close()
        report={'diagnostic_only':True,'motion_authorized':False,'truth_used':False,
                'shared_camera_stream':True,'counts':dict(shadow.counts),
                'max_residual_m':maxima,'supported':shadow.counts['window_1_supported']>=3}
        (args.output/'live_stereo_consistency.json').write_text(json.dumps(report,indent=2)+'\n')
        node.destroy_node()
        rclpy.try_shutdown()


if __name__=='__main__':
    main()
