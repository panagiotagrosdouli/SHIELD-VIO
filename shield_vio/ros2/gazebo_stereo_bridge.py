"""Convert the existing Gazebo lab's parallel cameras to a calibrated ROS stereo pair."""
from __future__ import annotations

import math
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np


def rig_from_world(path):
    model = ET.parse(path).getroot().find("world/model[@name='shield_lab_robot']")
    link = model.find("link[@name='base']")
    body = np.fromstring(link.findtext("pose"), sep=" ")
    poses = []
    for side in ("left", "right"):
        sensor = link.find(f"sensor[@name='{side}_camera']")
        pose = np.fromstring(sensor.findtext("pose"), sep=" ")
        if body.shape != (6,) or pose.shape != (6,) or not np.allclose(
            np.r_[body[3:], pose[3:]], 0.
        ):
            raise ValueError("only parallel cameras on an unrotated base are supported")
        poses.append(body[:3] + pose[:3])
    baseline = poses[0] - poses[1]
    if not np.allclose(baseline[[0, 2]], 0.) or baseline[1] <= 0:
        raise ValueError("right camera must be to the right of left camera")
    return poses, float(baseline[1])


def projection(k, baseline):
    matrix = np.asarray(k, dtype=float).reshape(3, 3)
    if not np.isfinite(matrix).all() or min(matrix[0, 0], matrix[1, 1]) <= 0:
        raise ValueError("invalid intrinsics")
    return np.column_stack((matrix, [-matrix[0, 0] * baseline, 0., 0.])).ravel().tolist()


def main():
    import argparse
    import copy

    import rclpy
    from geometry_msgs.msg import TransformStamped
    from rclpy.qos import qos_profile_sensor_data
    from sensor_msgs.msg import CameraInfo, Image
    from tf2_ros.static_transform_broadcaster import StaticTransformBroadcaster

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--world", type=Path, required=True)
    parser.add_argument("--imu-origin", action="store_true", help="base_link at base/IMU link origin")
    args = parser.parse_args()
    poses, baseline = rig_from_world(args.world)
    if args.imu_origin:
        link = ET.parse(args.world).getroot().find("world/model[@name='shield_lab_robot']/link[@name='base']")
        offset = np.fromstring(link.findtext("pose"), sep=" ")[:3]
        poses = [p - offset for p in poses]
    rclpy.init()
    node = rclpy.create_node("shield_gazebo_stereo_bridge")
    tf = StaticTransformBroadcaster(node)
    sides = ("left", "right")
    transforms = []
    publishers = {}
    buffers = {s: {"image": {}, "info": {}} for s in sides}
    last = -1
    count = 0

    def timestamp(m):
        return m.header.stamp.sec * 1_000_000_000 + m.header.stamp.nanosec

    for side, pos in zip(sides, poses):
        transform = TransformStamped()
        transform.header.frame_id = "base_link"  # Gazebo model origin, not link origin
        transform.child_frame_id = f"shield_{side}_optical"
        t, q = transform.transform.translation, transform.transform.rotation
        t.x, t.y, t.z = map(float, pos)
        # REP-103: optical +z forward, +x right, +y down.
        q.x, q.y, q.z, q.w = -0.5, 0.5, -0.5, 0.5
        transforms.append(transform)
        publishers[side] = (
            node.create_publisher(Image, f"/stereo/{side}/image_rect", 10),
            node.create_publisher(CameraInfo, f"/stereo/{side}/camera_info", 10),
        )
    tf.sendTransform(transforms)

    def receive(m, side, kind):
        nonlocal last, count
        stamp = timestamp(m)
        if stamp <= last:
            return
        buffer = buffers[side][kind]
        buffer[stamp] = m
        while len(buffer) > 40:
            buffer.pop(min(buffer))
        common = set.intersection(*(set(b) for s in sides for b in buffers[s].values()))
        for ts in sorted(common):
            if ts <= last:
                continue
            batch = []
            for index, s in enumerate(sides):
                image = buffers[s]["image"][ts]
                info = copy.deepcopy(buffers[s]["info"][ts])
                if ((image.width, image.height) != (info.width, info.height)
                        or any(not math.isfinite(x) or abs(x) > 1e-8 for x in info.d)):
                    raise ValueError("camera info incompatible with undistorted simulation")
                if index and not np.allclose(info.k, batch[0][1].k, atol=1e-6):
                    raise ValueError("stereo intrinsics differ")
                image.header.frame_id = f"shield_{s}_optical"
                info.header = image.header
                info.distortion_model = "plumb_bob"
                info.d = [0.] * 5
                info.r = np.eye(3).ravel().tolist()
                info.p = projection(info.k, baseline if index else 0.)
                batch.append((image, info))
            for s, (image, info) in zip(sides, batch):
                pub, meta = publishers[s]
                meta.publish(info)
                pub.publish(image)
            last = ts
            count += 1
        for s in sides:
            for b in buffers[s].values():
                for ts in list(b):
                    if ts <= last:
                        del b[ts]

    for s in sides:
        node.create_subscription(Image, f"/shield_lab/{s}/image",
                                 lambda m, side=s: receive(m, side, "image"), qos_profile_sensor_data)
        node.create_subscription(CameraInfo, f"/shield_lab/{s}/camera_info",
                                 lambda m, side=s: receive(m, side, "info"), qos_profile_sensor_data)
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        print(f"Published {count} exactly synchronized calibrated stereo pairs", flush=True)
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == "__main__":
    main()
