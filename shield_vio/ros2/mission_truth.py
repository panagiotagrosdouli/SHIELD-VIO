"""Evaluation-only Gazebo pose recorder; no publications or control inputs."""
import argparse
import csv
from pathlib import Path


def main():
    import rclpy
    from rclpy.qos import qos_profile_sensor_data
    from tf2_msgs.msg import TFMessage

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--obstacle-output", type=Path)
    a = p.parse_args()
    a.output.parent.mkdir(parents=True,exist_ok=True)
    rclpy.init()
    node = rclpy.create_node("mission_evaluation_truth")
    from contextlib import ExitStack
    with ExitStack() as stack:
        stream = stack.enter_context(a.output.open("w",newline=""))
        if a.obstacle_output:
            a.obstacle_output.parent.mkdir(parents=True,exist_ok=True)
            obstacle_stream = stack.enter_context(a.obstacle_output.open("w",newline=""))
            obstacle_writer = csv.writer(obstacle_stream)
            obstacle_writer.writerow(["timestamp_ns","parent","child","x","y","z"])

            def obstacle(msg):
                for t in msg.transforms:
                    ns=t.header.stamp.sec*10**9+t.header.stamp.nanosec
                    pos=t.transform.translation
                    obstacle_writer.writerow([ns,t.header.frame_id,t.child_frame_id,pos.x,pos.y,pos.z])
                obstacle_stream.flush()

            node.create_subscription(TFMessage,"/model/crossing_obstacle/pose",obstacle,qos_profile_sensor_data)
        writer=csv.writer(stream)
        writer.writerow(["timestamp_ns","x","y","z","qx","qy","qz","qw"])
        last=-1

        def receive(msg):
            nonlocal last
            for t in msg.transforms:
                if t.child_frame_id != "shield_lab_robot" or t.header.frame_id not in ("shield_lab","world"):
                    continue
                ns=t.header.stamp.sec*10**9+t.header.stamp.nanosec
                if ns <= last:
                    continue
                last=ns
                p,q=t.transform.translation,t.transform.rotation
                writer.writerow([ns,p.x,p.y,p.z,q.x,q.y,q.z,q.w])
                stream.flush()

        node.create_subscription(TFMessage,"/model/shield_lab_robot/pose",receive,qos_profile_sensor_data)
        try:
            rclpy.spin(node)
        except KeyboardInterrupt:
            pass
        finally:
            node.destroy_node()
            rclpy.try_shutdown()


if __name__=="__main__":
    main()
