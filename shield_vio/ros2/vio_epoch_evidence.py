"""Read the actual corrected OpenVINS stream without publishing odometry or TF."""
import argparse
import csv
import math
import time
from pathlib import Path


def main():
    import rclpy
    from nav_msgs.msg import Odometry
    from rclpy.qos import qos_profile_sensor_data

    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--duration",type=float,required=True)
    a=p.parse_args()
    if not math.isfinite(a.duration) or a.duration<=0:
        p.error("duration must be positive")
    rclpy.init()
    node=rclpy.create_node("vio_epoch_evidence")
    with a.output.open("x",newline="") as stream:
        writer=csv.writer(stream)
        writer.writerow(["timestamp_ns","x","y","z","qx","qy","qz","qw","frame_id"])
        last=-1
        def pose(m):
            nonlocal last
            t=m.header.stamp.sec*10**9+m.header.stamp.nanosec
            x,q=m.pose.pose.position,m.pose.pose.orientation
            values=(x.x,x.y,x.z,q.x,q.y,q.z,q.w)
            if (t<=last or m.header.frame_id!="global" or m.child_frame_id!="imu"
                    or not all(math.isfinite(v) for v in (*values,*m.pose.covariance))
                    or abs(math.sqrt(sum(v*v for v in values[3:]))-1)>.001
                    or any(m.pose.covariance[i*7]<0 for i in range(6))):
                return
            writer.writerow([t,*values,m.header.frame_id])
            stream.flush()
            last=t
        node.create_subscription(Odometry,"/ov_msckf/shield_fused_odom",pose,qos_profile_sensor_data)
        try:
            end=time.monotonic()+a.duration
            while rclpy.ok() and time.monotonic()<end:
                rclpy.spin_once(node,timeout_sec=.1)
        finally:
            node.destroy_node()
            rclpy.try_shutdown()


if __name__=="__main__":
    main()
