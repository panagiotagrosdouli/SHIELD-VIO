"""Preserve upstream OpenVINS IMU-origin odometry, timestamps, twist and covariance."""
import math


def main():
    import rclpy
    from geometry_msgs.msg import TransformStamped
    from nav_msgs.msg import Odometry
    from tf2_ros import TransformBroadcaster

    rclpy.init()
    node = rclpy.create_node("shield_live_openvins_adapter")
    pub = node.create_publisher(Odometry, "/mission/odom", 20)
    tf = TransformBroadcaster(node)
    last = -1

    def receive(msg):
        nonlocal last
        p, q = msg.pose.pose.position, msg.pose.pose.orientation
        stamp = msg.header.stamp.sec * 10**9 + msg.header.stamp.nanosec
        vals = [p.x, p.y, p.z, q.x, q.y, q.z, q.w, *msg.pose.covariance, *msg.twist.covariance]
        v, w = msg.twist.twist.linear, msg.twist.twist.angular
        vals += [v.x, v.y, v.z, w.x, w.y, w.z]
        if (msg.header.frame_id != "global" or msg.child_frame_id != "imu"
                or stamp <= last or not all(math.isfinite(x) for x in vals)
                or abs(q.x*q.x + q.y*q.y + q.z*q.z + q.w*q.w - 1) > 1e-3):
            return
        last = stamp
        msg.header.frame_id, msg.child_frame_id = "odom", "base_link"
        transform = TransformStamped()
        transform.header, transform.child_frame_id = msg.header, msg.child_frame_id
        transform.transform.translation.x = p.x
        transform.transform.translation.y = p.y
        transform.transform.translation.z = p.z
        transform.transform.rotation = q
        tf.sendTransform(transform)
        pub.publish(msg)

    node.create_subscription(Odometry, "/ov_msckf/odomimu", receive, 20)
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == "__main__":
    main()
