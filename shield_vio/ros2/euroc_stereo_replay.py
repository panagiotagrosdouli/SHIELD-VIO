"""Replay actual EuRoC stereo images with calibrated rectification and source time."""
from __future__ import annotations

import argparse
import time
from pathlib import Path

import cv2
import numpy as np
import yaml

from shield_vio.datasets.euroc import read_camera_frames


def calibration(root):
    cameras = [
        yaml.safe_load((root / "mav0" / c / "sensor.yaml").read_text())
        for c in ("cam0", "cam1")
    ]
    size = tuple(cameras[0]["resolution"])
    if size != tuple(cameras[1]["resolution"]):
        raise ValueError("stereo resolutions differ")
    matrices, distortion, body = [], [], []
    for c in cameras:
        if c["camera_model"] != "pinhole" or c["distortion_model"] not in ("radial-tangential", "radtan"):
            raise ValueError("only EuRoC pinhole/radtan calibration is supported")
        fx, fy, cx, cy = c["intrinsics"]
        matrices.append(np.array([[fx, 0., cx], [0., fy, cy], [0., 0., 1.]]))
        d = np.asarray(c["distortion_coefficients"], dtype=float)
        if d.shape != (4,) or not np.isfinite(d).all():
            raise ValueError("expected four finite radtan coefficients")
        distortion.append(d)
        t = np.asarray(c["T_BS"]["data"], dtype=float).reshape(4, 4)
        if (not np.isfinite(t).all() or not np.allclose(t[3], [0, 0, 0, 1])
                or not np.allclose(t[:3, :3].T @ t[:3, :3], np.eye(3), atol=1e-5)
                or not np.isclose(np.linalg.det(t[:3, :3]), 1., atol=1e-5)):
            raise ValueError("invalid T_BS")
        body.append(t)
    relative = np.linalg.inv(body[1]) @ body[0]
    r0, r1, p0, p1, _, _, _ = cv2.stereoRectify(
        matrices[0], distortion[0], matrices[1], distortion[1], size,
        relative[:3, :3].copy(), relative[:3, 3].reshape(3, 1).copy(), flags=cv2.CALIB_ZERO_DISPARITY, alpha=0,
    )
    if not np.isfinite(p1).all() or not p1[0, 0] > 0 or not p1[0, 3] < 0:
        raise ValueError("expected positive horizontal stereo baseline")
    maps, transforms = [], []
    for k, d, r, p, t in zip(matrices, distortion, (r0, r1), (p0, p1), body):
        maps.append(cv2.initUndistortRectifyMap(k, d, r, p[:, :3], size, cv2.CV_32FC1))
        transform = t.copy()
        transform[:3, :3] = t[:3, :3] @ r.T
        transforms.append(transform)
    return size, maps, (p0, p1), transforms


def quaternion(rotation):
    # Rodrigues is numerically stable near pi; ROS convention is xyzw.
    vector = cv2.Rodrigues(rotation)[0].ravel()
    angle = np.linalg.norm(vector)
    xyz = vector * (np.sin(angle / 2) / angle) if angle > 1e-12 else vector / 2
    return (*map(float, xyz), float(np.cos(angle / 2)))


def main():
    import rclpy
    from builtin_interfaces.msg import Time
    from geometry_msgs.msg import TransformStamped
    from rosgraph_msgs.msg import Clock
    from sensor_msgs.msg import CameraInfo, Image
    from tf2_ros.static_transform_broadcaster import StaticTransformBroadcaster

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sequence", type=Path)
    parser.add_argument("--rate", type=float, default=0.5, help="replay speed relative to source")
    parser.add_argument("--startup", type=float, default=8.)
    parser.add_argument("--linger", type=float, default=5.)
    args = parser.parse_args()
    if not (np.isfinite(args.rate) and 0 < args.rate <= 1
            and np.isfinite(args.startup) and args.startup >= 0
            and np.isfinite(args.linger) and args.linger >= 0):
        parser.error("rate must be in (0,1]; startup and linger must be finite and nonnegative")
    left, right = (read_camera_frames(args.sequence, c) for c in ("cam0", "cam1"))
    if [f.timestamp_ns for f in left] != [f.timestamp_ns for f in right]:
        raise ValueError("exact stereo timestamps required; no silent pairing or omission")
    size, maps, projections, transforms = calibration(args.sequence)
    rclpy.init()
    node = rclpy.create_node("shield_euroc_stereo")
    clock = node.create_publisher(Clock, "/clock", 10)
    broadcaster = StaticTransformBroadcaster(node)
    sides = ("left", "right")
    frames = [f"euroc_{s}_rect_optical" for s in sides]
    images = [node.create_publisher(Image, f"/stereo/{s}/image_rect", 10) for s in sides]
    infos = [node.create_publisher(CameraInfo, f"/stereo/{s}/camera_info", 10) for s in sides]

    def stamp(ns):
        sec, nanosec = divmod(ns, 1_000_000_000)
        return Time(sec=sec, nanosec=nanosec)

    static = []
    for frame, transform in zip(frames, transforms):
        msg = TransformStamped()
        msg.header.frame_id, msg.child_frame_id = "base_link", frame
        t = msg.transform.translation
        t.x, t.y, t.z = map(float, transform[:3, 3])
        q = msg.transform.rotation
        q.x, q.y, q.z, q.w = quaternion(transform[:3, :3])
        static.append(msg)
    try:
        broadcaster.sendTransform(static)
        first = left[0].timestamp_ns
        clock.publish(Clock(clock=stamp(first)))
        time.sleep(args.startup)
        if not all(p.get_subscription_count() for p in images + infos):
            raise RuntimeError("no subscriber on at least one stereo input")
        previous = first
        for a, b in zip(left, right):
            if not rclpy.ok():
                break
            ns = a.timestamp_ns
            # Do not catch up by bursting frames after a slow decode.
            time.sleep((ns - previous) / 1e9 / args.rate)
            previous = ns
            batch = []
            for frame, f, remap, p in zip(frames, (a, b), maps, projections):
                raw = cv2.imread(str(f.image_path), cv2.IMREAD_GRAYSCALE)
                if raw is None or raw.shape[::-1] != size:
                    raise ValueError(f"invalid image {f.image_path}")
                pixels = cv2.remap(raw, *remap, cv2.INTER_LINEAR)
                image = Image()
                image.header.stamp, image.header.frame_id = stamp(ns), frame
                image.width, image.height = size
                image.encoding, image.step = "mono8", size[0]
                image.data = pixels.tobytes()
                info = CameraInfo()
                info.header = image.header
                info.width, info.height = size
                info.distortion_model = "plumb_bob"
                info.d = [0.] * 5
                info.k = p[:, :3].ravel().tolist()
                info.r = np.eye(3).ravel().tolist()
                info.p = p.ravel().tolist()
                batch.append((image, info))
            clock.publish(Clock(clock=stamp(ns)))
            for pub, meta, (image, info) in zip(images, infos, batch):
                meta.publish(info)
                pub.publish(image)
            rclpy.spin_once(node, timeout_sec=0.)
        time.sleep(args.linger)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == "__main__":
    main()
