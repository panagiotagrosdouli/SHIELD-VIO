"""Non-actuating, simulator-only live independent stop observer."""
from collections import deque
import math
import time
from shield_vio.ros2.stop_evidence import estimate_stop


class LiveStopMonitor:
    def __init__(self, stop_ns):
        self.stop_ns=stop_ns
        self.stereo=deque(maxlen=400)
        self.echoes=deque(maxlen=400)
        self.fault=None

    def stereo_sample(self,row,wall):
        if self.stereo and int(row['timestamp_ns'])<=int(self.stereo[-1][0]['timestamp_ns']):
            self.fault='nonmonotonic stereo'
        self.stereo.append((row,wall))

    def command_echo(self,stamp,values,wall):
        if len(values)!=6 or any(not math.isfinite(v) or v!=0. for v in values):
            self.fault='nonzero or invalid command echo'
        self.echoes.append((stamp,wall))

    def check(self,now,wall,clock_wall,unique_publishers):
        result={'confirmed':False,'motion_authorized':False,'truth_used':False}
        if self.fault:
            return result | {'reason':self.fault}
        if not unique_publishers or not 0<=wall-clock_wall<=.5:
            return result | {'reason':'unverified publisher ownership or stale clock'}
        if not self.stereo or not 0<=wall-self.stereo[-1][1]<=.5:
            return result | {'reason':'stale independent stereo'}
        echoes=[(s,w) for s,w in self.echoes if now-2_000_000_000<=s<=now]
        if (len(echoes)<10 or echoes[0][0]-(now-2_000_000_000)>250_000_000 or
                not 0<=wall-echoes[-1][1]<=.25 or now-echoes[-1][0]>250_000_000 or
                any(not 0<=b[0]-a[0]<=250_000_000 or not 0<b[1]-a[1]<=.25 for a,b in zip(echoes,echoes[1:]))):
            return result | {'reason':'insufficient fresh continuous zero command echoes'}
        result=estimate_stop([r for r,_ in self.stereo],
                             [{'timestamp_ns':self.stop_ns,'linear_x':0.,'reason':'completed'}],self.stop_ns,now)
        return result | {'zero_echo_samples':len(echoes),'publisher_ownership_checked':True}


def observe_live_stop(node,pub,stop_ns,clock_snapshot,seconds=15.):
    """Continue issuing only zero through the existing sole simulator publisher.

    The echo is ROS command transport evidence, not motor acknowledgement.
    """
    import rclpy
    from geometry_msgs.msg import Twist
    from nav_msgs.msg import Odometry
    from rclpy.qos import qos_profile_sensor_data

    monitor=LiveStopMonitor(stop_ns)
    def stereo(m):
        t=m.header.stamp.sec*10**9+m.header.stamp.nanosec
        if t<stop_ns:
            return
        p,q=m.pose.pose.position,m.pose.pose.orientation
        cov=m.pose.covariance
        if (not all(math.isfinite(x) for x in (p.x,p.y,p.z,q.x,q.y,q.z,q.w,*cov)) or
                any(not 0<=cov[i*7]<=1. for i in (0,1,5))):
            monitor.fault='invalid independent stereo pose covariance'
            return
        monitor.stereo_sample(dict(timestamp_ns=t,x=p.x,y=p.y,qx=q.x,qy=q.y,qz=q.z,qw=q.w,
                                   frame_id=m.header.frame_id,child_frame_id=m.child_frame_id),time.monotonic())

    def echo(m):
        now,_=clock_snapshot()
        if now is not None and now>=stop_ns:
            monitor.command_echo(now,(*[getattr(m.linear,k) for k in ('x','y','z')],
                                      *[getattr(m.angular,k) for k in ('x','y','z')]),time.monotonic())

    stereo_sub=node.create_subscription(Odometry,'/shield_slam/odom',stereo,qos_profile_sensor_data)
    echo_sub=node.create_subscription(Twist,'/shield_lab/gz_cmd_vel',echo,10)
    deadline=time.monotonic()+seconds
    last_publish=-math.inf; previous_clock=stop_ns; ownership_since=None
    report={'confirmed':False,'motion_authorized':False,'reason':'live stop deadline'}
    try:
        while rclpy.ok() and time.monotonic()<deadline:
            wall=time.monotonic()
            if wall-last_publish>=.05:
                pub.publish(Twist()); last_publish=wall
            rclpy.spin_once(node,timeout_sec=.01)
            now,clock_wall=clock_snapshot()
            if now is None or now<previous_clock:
                monitor.fault='missing or regressed simulation clock'
                break
            previous_clock=now
            cmd_pubs=node.get_publishers_info_by_topic('/shield_lab/gz_cmd_vel')
            stereo_pubs=node.get_publishers_info_by_topic('/shield_slam/odom')
            unique=(len(cmd_pubs)==1 and cmd_pubs[0].node_name==node.get_name() and
                    cmd_pubs[0].node_namespace==node.get_namespace() and len(stereo_pubs)==1 and
                    stereo_pubs[0].node_name=='stereo_odometry' and stereo_pubs[0].node_namespace=='/shield_slam')
            if not unique:
                ownership_since=None
            elif ownership_since is None:
                ownership_since=now
            report=monitor.check(now,time.monotonic(),clock_wall,ownership_since is not None and now-ownership_since>=2_000_000_000)
            if report['confirmed'] or monitor.fault:
                break
        if monitor.fault:
            report={'confirmed':False,'motion_authorized':False,'truth_used':False,'reason':monitor.fault}
        return report | {'stop_ns':stop_ns,'diagnostic_only':True,'command_echo_not_actuator_ack':True,
                         'zero_echo_trace':[{'timestamp_ns':s,'wall_s':w} for s,w in monitor.echoes]}
    finally:
        pub.publish(Twist())
        node.destroy_subscription(stereo_sub); node.destroy_subscription(echo_sub)
