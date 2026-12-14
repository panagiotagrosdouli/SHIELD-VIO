"""Capture moving Gazebo stereo/IMU with separately stored model-pose truth."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import time
from pathlib import Path

import numpy as np
from PIL import Image as PILImage

from shield_vio.ros2.sensor_capture import decode_image, exact_pairs
from shield_vio.ros2.moving_capture import command, validate_truth


def main():
    import rclpy
    from rclpy.qos import qos_profile_sensor_data
    from sensor_msgs.msg import CameraInfo, Image, Imu
    from geometry_msgs.msg import Twist
    from tf2_msgs.msg import TFMessage

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    out = args.output
    out.mkdir(parents=True, exist_ok=False)
    images = {"left": {}, "right": {}}
    info = {}
    imu = {}
    errors = []
    truth = {}
    commands = []
    start_ns = None

    def stamp(msg):
        return msg.header.stamp.sec * 1_000_000_000 + msg.header.stamp.nanosec

    def append(target, t, value):
        if t < 0 or (target and t <= next(reversed(target))):
            errors.append("non-increasing sensor time")
            return
        target[t] = value

    def camera(msg, side):
        try:
            if (msg.width, msg.height) != (320, 240):
                raise ValueError("unexpected resolution")
            a = decode_image(msg.data, msg.width, msg.height, msg.step, msg.encoding)
            append(images[side], stamp(msg), a)
        except ValueError as exc:
            errors.append(str(exc))

    def calibration(msg, side):
        data = {"width": msg.width, "height": msg.height, "k": list(msg.k),
                "d": list(msg.d), "r": list(msg.r), "p": list(msg.p),
                "distortion_model": msg.distortion_model, "frame_id": msg.header.frame_id}
        if (msg.width, msg.height) != (320, 240) or msg.k[0] <= 0 or msg.k[4] <= 0:
            errors.append("invalid camera intrinsics")
        elif side in info and data != info[side]:
            errors.append("camera calibration changed")
        else:
            info[side] = data

    def inertial(msg):
        a, w = msg.linear_acceleration, msg.angular_velocity
        values = [a.x, a.y, a.z, w.x, w.y, w.z]
        if not np.isfinite(values).all():
            errors.append("nonfinite IMU")
        else:
            append(imu, stamp(msg), values)

    def model_pose(msg):
        for transform in msg.transforms:
            if transform.child_frame_id != "shield_lab_robot":
                continue
            if transform.header.frame_id not in ("shield_lab", "world"):
                errors.append("unexpected model parent frame: " + transform.header.frame_id)
                continue
            p, q = transform.transform.translation, transform.transform.rotation
            append(truth, stamp(transform), [p.x, p.y, p.z, q.w, q.x, q.y, q.z])

    rclpy.init()
    node = rclpy.create_node("shield_lab_moving_capture")
    pub = node.create_publisher(Twist, "/shield_lab/gz_cmd_vel", 1)
    node.create_subscription(TFMessage, "/model/shield_lab_robot/pose", model_pose, qos_profile_sensor_data)

    def send(v, w):
        msg = Twist()
        msg.linear.x, msg.angular.z = float(v), float(w)
        pub.publish(msg)
    for side in images:
        node.create_subscription(Image, f"/shield_lab/{side}/image",
                                 lambda m, s=side: camera(m, s), qos_profile_sensor_data)
        node.create_subscription(CameraInfo, f"/shield_lab/{side}/camera_info",
                                 lambda m, s=side: calibration(m, s), qos_profile_sensor_data)
    node.create_subscription(Imu, "/shield_lab/imu", inertial, qos_profile_sensor_data)
    try:
        deadline = time.monotonic() + 180
        selected = selected_imu = None
        while time.monotonic() < deadline:
            rclpy.spin_once(node, timeout_sec=0.1)
            if errors:
                raise ValueError(errors[0])
            if start_ns is None and len(info) == 2 and all(images.values()) and imu and truth:
                start_ns = max(next(reversed(imu)), *(next(reversed(v)) for v in images.values()))
            if start_ns is not None:
                now = next(reversed(imu))
                elapsed = (now - start_ns) * 1e-9
                if not commands or now - commands[-1][0] >= 50_000_000:
                    v, w = command(elapsed)
                    send(v, w)
                    commands.append([now, v, w])
                end_ns = start_ns + 18_000_000_000
                if (now > end_ns and min(next(reversed(v)) for v in images.values()) >= end_ns
                        and next(reversed(truth)) >= end_ns):
                    send(0.0, 0.0)
                    left = [t for t in images["left"] if start_ns <= t <= end_ns]
                    right = [t for t in images["right"] if start_ns <= t <= end_ns]
                    n = len(set(left) & set(right))
                    if n < 320:
                        raise ValueError("insufficient exact paired frames in fixed interval")
                    selected, selected_imu = exact_pairs(left, right, list(imu), count=n)
                    break
            if max(map(len, images.values())) > 520 or len(imu) > 14000:
                raise ValueError("capture limit exceeded before synchronized support")
        if selected is None or selected_imu is None:
            raise ValueError(f"capture timeout: left/right/IMU={list(map(len, images.values()))}/{len(imu)}")
        if selected[-1] - selected[0] < 17_000_000_000:
            raise ValueError("insufficient camera time span")
        if np.max(np.diff(selected)) > 150_000_000 or np.max(np.diff(selected_imu)) > 25_000_000:
            raise ValueError("sensor gap exceeds moving bench contract")
        path_m = validate_truth(list(truth), list(truth.values()), int(selected[0]), int(selected[-1]))
        for side in images:
            directory = out / side
            directory.mkdir()
            for t in selected:
                frame = images[side][int(t)]
                PILImage.fromarray(frame).save(directory / f"{t}.png")
        first = int(selected[0])
        left, right = images["left"][first], images["right"][first]
        if min(float(left.std()), float(right.std())) < 1 or np.array_equal(left, right):
            raise ValueError("blank or identical stereo render")
        with (out / "imu.csv").open("w", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(["timestamp_ns", "ax", "ay", "az", "gx", "gy", "gz"])
            writer.writerows([int(t), *imu[int(t)]] for t in selected_imu)
        (out / "camera_info.json").write_text(json.dumps(info, indent=2, allow_nan=False))
        eval_dir = out / "evaluation_only"
        eval_dir.mkdir()
        with (eval_dir / "model_pose.csv").open("w", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(["timestamp_ns", "px", "py", "pz", "qw", "qx", "qy", "qz"])
            writer.writerows([t, *v] for t, v in truth.items())
        with (eval_dir / "command_trace.csv").open("w", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(["timestamp_ns", "vx", "wz"])
            writer.writerows(commands)
        report = {"schema": "SHIELD_VIO_GAZEBO_MOVING_STEREO_IMU_V1",
                  "synthetic": True, "rendered_images": True, "hardware": False,
                  "stationary_sensor_bench": False, "estimator_run": False,
                  "motion_profile_start_ns": start_ns, "reference_path_length_m": path_m,
                  "reference_source": "Gazebo model pose, not wheel odometry",
                  "ground_truth_evaluation_only": True, "closed_loop_shield": False,
                  "camera_pairs": len(selected), "imu_samples": len(selected_imu),
                  "camera_median_hz": float(1e9 / np.median(np.diff(selected))),
                  "imu_median_hz": float(1e9 / np.median(np.diff(selected_imu))),
                  "max_camera_gap_s": float(np.max(np.diff(selected)) * 1e-9),
                  "max_imu_gap_s": float(np.max(np.diff(selected_imu)) * 1e-9),
                  "exact_pair_timestamps_ns": selected.tolist(),
                  "nominal_stereo_baseline_m": 0.12,
                  "calibration_extrinsics_verified": False, "training_authorized": False}
        report["sha256"] = {str(p.relative_to(out)): hashlib.sha256(p.read_bytes()).hexdigest()
                            for p in sorted(out.rglob("*")) if p.is_file()}
        (out / "capture_manifest.json").write_text(json.dumps(report, indent=2, allow_nan=False))
        print(json.dumps({k: v for k, v in report.items() if k != "sha256"}))
    finally:
        send(0.0, 0.0)
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == "__main__":
    main()
