"""Passive independent RTAB-Map stereo odometry evidence for the moving pilot."""
import argparse
import csv
import math
from pathlib import Path
import time


def main():
    import rclpy
    from nav_msgs.msg import Odometry
    from rclpy.qos import qos_profile_sensor_data
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--output',type=Path,required=True); p.add_argument('--duration',type=float,required=True); a=p.parse_args()
    if not math.isfinite(a.duration) or a.duration<=0: p.error('invalid duration')
    rclpy.init(); node=rclpy.create_node('shield_stereo_odom_evidence'); last=-1
    with a.output.open('x',newline='') as f:
        w=csv.writer(f); w.writerow(['timestamp_ns','x','y','z','qx','qy','qz','qw','frame_id','child_frame_id']); f.flush()
        def receive(m):
            nonlocal last
            t=m.header.stamp.sec*10**9+m.header.stamp.nanosec; p,q=m.pose.pose.position,m.pose.pose.orientation
            vals=(p.x,p.y,p.z,q.x,q.y,q.z,q.w)
            if t<=last or m.header.frame_id!='odom' or m.child_frame_id!='base_link' or not all(math.isfinite(x) for x in (*vals,*m.pose.covariance)) or abs(math.sqrt(sum(x*x for x in vals[3:]))-1)>.001 or any(m.pose.covariance[i*7]<0 for i in range(6)): return
            last=t; w.writerow([t,*vals,m.header.frame_id,m.child_frame_id]); f.flush()
        node.create_subscription(Odometry,'/shield_slam/odom',receive,qos_profile_sensor_data)
        try:
            end=time.monotonic()+a.duration
            while rclpy.ok() and time.monotonic()<end: rclpy.spin_once(node,timeout_sec=.1)
        finally: node.destroy_node(); rclpy.try_shutdown()


if __name__=='__main__': main()
