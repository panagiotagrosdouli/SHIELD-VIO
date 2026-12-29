"""Convert reviewed Gazebo capture into isolated sensor-only ROS1 input and nominal rig config."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
from PIL import Image

from scripts.build_euroc_stereo_ros1_bag import build_bag

CAPTURE_SCHEMA = "SHIELD_VIO_GAZEBO_MOVING_STEREO_IMU_V1"
OPTICAL_TO_IMU = np.array([[0, 0, 1], [-1, 0, 0], [0, -1, 0]], dtype=float)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def nominal_rig(sdf, info):
    robot = ET.parse(sdf).getroot().find("world/model[@name='shield_lab_robot']")
    base = robot.find("link[@name='base']")
    imu = base.find("sensor[@name='imu']")
    if imu is None or any(float(x) != 0 for x in imu.findtext("pose", "0 0 0 0 0 0").split()):
        raise ValueError("unexpected IMU pose")
    config = {}
    centers = []
    for side in ("left", "right"):
        camera = base.find(f"sensor[@name='{side}_camera']")
        pose = np.array(list(map(float, camera.findtext("pose").split())))
        if pose.shape != (6,) or np.any(pose[3:] != 0):
            raise ValueError("unexpected camera mounting")
        entry = info[side]
        k = np.array(entry["k"]).reshape(3, 3)
        p = np.array(entry["p"]).reshape(3, 4)
        if ((entry["width"], entry["height"]) != (320, 240)
                or entry["distortion_model"] != "plumb_bob"
                or np.any(np.array(entry["d"]) != 0)
                or not np.allclose(np.array(entry["r"]).reshape(3, 3), np.eye(3))
                or not np.allclose(p[:, :3], k)
                or k[0, 0] <= 0 or k[1, 1] <= 0):
            raise ValueError("unexpected camera projection")
        t = np.eye(4)
        t[:3, :3] = OPTICAL_TO_IMU
        t[:3, 3] = pose[:3]
        config[side] = {"T_imu_cam": t.tolist(), "intrinsics": [float(k[0, 0]), float(k[1, 1]),
                       float(k[0, 2]), float(k[1, 2])], "projection_tx": float(p[0, 3])}
        centers.append(pose[:3])
    baseline = centers[0] - centers[1]
    measured = -config["right"]["projection_tx"] / config["right"]["intrinsics"][0]
    if (not np.allclose(baseline, [0, 0.12, 0], atol=1e-8)
            or not np.isclose(measured, 0.12, atol=1e-6) or config["left"]["projection_tx"] != 0):
        raise ValueError("SDF baseline and stereo projection disagree")
    return config


def prepare(source, output):
    capture = source / "capture"
    m = json.loads((capture / "capture_manifest.json").read_text())
    if (m["schema"] != CAPTURE_SCHEMA or not m["synthetic"] or not m["rendered_images"]
            or m["hardware"] or m["stationary_sensor_bench"] or m["estimator_run"]
            or not m["ground_truth_evaluation_only"] or m["training_authorized"]):
        raise ValueError("source provenance mismatch")
    stamps = m["exact_pair_timestamps_ns"]
    if len(stamps) != 360 or np.any(np.diff(stamps) != 50_000_000):
        raise ValueError("unexpected exact stereo support")
    sensors = {"camera_info.json", "imu.csv"} | {f"{s}/{t}.png" for s in ("left", "right") for t in stamps}
    for path in sensors:
        if sha(capture / path) != m["sha256"][path]:
            raise ValueError(f"source hash mismatch: {path}")
    rig = nominal_rig(source / "generated/sensor_lab.sdf", json.loads((capture / "camera_info.json").read_text()))
    output.mkdir(parents=True, exist_ok=False)
    asl = output / "sensor_asl"
    for index, side in enumerate(("left", "right")):
        dest = asl / "mav0" / f"cam{index}"
        (dest / "data").mkdir(parents=True)
        with (dest / "data.csv").open("w", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(["#timestamp [ns]", "filename"])
            for t in stamps:
                name = f"{t}.png"
                with Image.open(capture / side / name) as image:
                    if image.size != (320, 240):
                        raise ValueError("camera dimensions changed")
                    image.convert("L").save(dest / "data" / name)
                writer.writerow([t, name])
    imu = list(csv.DictReader((capture / "imu.csv").open()))
    if len(imu) != 3593 or np.any(np.diff([int(row["timestamp_ns"]) for row in imu]) != 5_000_000):
        raise ValueError("unexpected IMU support")
    dest = asl / "mav0/imu0"
    dest.mkdir()
    with (dest / "data.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["#timestamp [ns]", "gx", "gy", "gz", "ax", "ay", "az"])
        writer.writerows([row[k] for k in ("timestamp_ns", "gx", "gy", "gz", "ax", "ay", "az")] for row in imu)
    bag = output / "sensor.bag"
    receipt = build_bag(asl, bag)
    from rosbags.rosbag1 import Reader
    with Reader(bag) as reader:
        counts = {c.topic: c.msgcount for c in reader.connections}
    if counts != {"/imu0": 3593, "/cam0/image_raw": 360, "/cam1/image_raw": 360}:
        raise ValueError("bag topic inventory differs from sensor-only contract")
    report = {"schema": "SHIELD_VIO_GAZEBO_OPENVINS_INPUT_V1", "source_manifest_sha256": sha(capture / "capture_manifest.json"),
              "world_sha256": sha(source / "generated/sensor_lab.sdf"), "bag": receipt, "topic_counts": counts,
              "nominal_rig": rig, "optical_convention": "camera x right y down z forward; IMU x forward y left z up",
              "calibration_extrinsics_independently_verified": False, "ground_truth_in_bag": False,
              "image_conversion": "Pillow RGB to mono8", "training_authorized": False}
    (output / "replay_input.json").write_text(json.dumps(report, indent=2, allow_nan=False))
    print(json.dumps(report, indent=2))


def configure(template, output):
    rig = json.loads((output / "replay_input.json").read_text())["nominal_rig"]
    dest = output / "config"
    dest.mkdir()
    config = (template / "estimator_config.yaml").read_text()
    fixed = {"calib_cam_extrinsics": "false", "calib_cam_intrinsics": "false",
             "calib_cam_timeoffset": "false", "try_zupt": "true", "zupt_only_at_beginning": "true",
             "init_imu_thresh": "0.1", "num_opencv_threads": "1",
             }
    for key, value in fixed.items():
        config, count = re.subn(
            rf"(?m)^([ \\t]*{re.escape(key)}:).*$",
            lambda match: f"{match.group(1)} {value}",
            config,
        )
        if count != 1:
            raise ValueError(f"missing upstream config key: {key}")
    (dest / "estimator_config.yaml").write_text(config)
    # Gazebo's <imu/> sensor has no stochastic noise model.  Do not silently
    # inherit the EuRoC densities from the upstream IMU template: they are
    # materially larger than this simulator's measured sensor model. Preserve
    # the upstream indentation so nested imu0 YAML remains valid.
    imu_config = (template / "kalibr_imu_chain.yaml").read_text()
    for key, value in {
        "accelerometer_noise_density": "1.0e-5",
        "accelerometer_random_walk": "1.0e-6",
        "gyroscope_noise_density": "1.0e-6",
        "gyroscope_random_walk": "1.0e-7",
    }.items():
        imu_config, count = re.subn(
            rf"(?m)^([ \\t]*{re.escape(key)}:).*$",
            lambda match: f"{match.group(1)} {value}",
            imu_config,
        )
        if count != 1:
            raise ValueError(f"missing upstream IMU config key: {key}")
    (dest / "kalibr_imu_chain.yaml").write_text(imu_config)
    lines = ["%YAML:1.0", ""]
    for i, side in enumerate(("left", "right")):
        camera = rig[side]
        lines += [f"cam{i}:", "  T_imu_cam:"]
        lines += ["    - " + json.dumps(row) for row in camera["T_imu_cam"]]
        lines += [f"  cam_overlaps: [{1-i}]", "  camera_model: pinhole",
                  "  distortion_coeffs: [0.0, 0.0, 0.0, 0.0]", "  distortion_model: radtan",
                  "  intrinsics: " + json.dumps(camera["intrinsics"]),
                  "  resolution: [320, 240]", f"  rostopic: /cam{i}/image_raw"]
    (dest / "kalibr_imucam_chain.yaml").write_text("\n".join(lines) + "\n")
    (output / "config_hashes.json").write_text(json.dumps({p.name: sha(p) for p in sorted(dest.iterdir())}, indent=2))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", type=Path)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--template", type=Path)
    args = p.parse_args()
    if args.source is not None:
        prepare(args.source, args.output)
    if args.template is not None:
        configure(args.template, args.output)
