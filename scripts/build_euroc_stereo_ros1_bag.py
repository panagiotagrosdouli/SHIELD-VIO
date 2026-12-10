#!/usr/bin/env python3
"""Build a sensor-only ROS1 replay bag from a registered stereo ASL stream."""
from __future__ import annotations

import argparse
import hashlib
import heapq
import json
from pathlib import Path

import numpy as np
from PIL import Image

from shield_vio.datasets.euroc import read_camera_frames, read_imu_samples


def sha(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


# Development-only exception, based on the recorded V1_02 diagnostic.
V102_SUBSET = "cbf0235c70d4d81bc145a1bf76db8c70c863f9166d64a484319ab85de9cad346"
V102_UNPAIRED_NS = 1403715609412143104


def pair_frames(left, right, acquisition):
    a = [f.timestamp_ns for f in left]
    b = [f.timestamp_ns for f in right]
    if not a or not b or any(x >= y for seq in (a, b) for x, y in zip(seq, seq[1:])):
        raise ValueError("nonempty strictly increasing stereo streams required")
    if a == b:
        return left, right, {"policy": "exact", "omitted_cam0_ns": [], "omitted_cam1_ns": []}
    source = acquisition.get("source", {})
    if (acquisition.get("sequence") == "V1_02_medium"
            and acquisition.get("split") == "calibration"
            and acquisition.get("confirmatory") is False
            and source.get("kind") == "huggingface_aggregate_zip_range"
            and source.get("subset_sha256") == V102_SUBSET
            and source.get("expected_subset_sha256") == V102_SUBSET
            and len(a) == 1710 and len(b) == 1711
            and a == b[:-1] and b[-1] == V102_UNPAIRED_NS):
        return left, right[:-1], {"policy": "registered_v102_single_terminal_cam1_omission",
                                  "omitted_cam0_ns": [], "omitted_cam1_ns": [b[-1]]}
    raise ValueError("EuRoC stereo frame timestamps must match exactly")


def build_bag(source: Path, destination: Path) -> dict:
    from rosbags.rosbag1 import Writer
    from rosbags.typesys import Stores, get_typestore

    left = read_camera_frames(source, camera="cam0")
    right = read_camera_frames(source, camera="cam1")
    samples = read_imu_samples(source)
    if not left or not right or not samples:
        raise ValueError("all three sensor streams must be nonempty")
    source_receipt = source / "development_acquisition_receipt.json"
    acquisition = json.loads(source_receipt.read_text()) if source_receipt.is_file() else {}
    left, right, pairing = pair_frames(left, right, acquisition)
    if destination.exists():
        raise FileExistsError(destination)
    store = get_typestore(Stores.ROS1_NOETIC)
    t = store.types
    def header(index, stamp, frame):
        sec, nsec = divmod(stamp, 1_000_000_000)
        return t["std_msgs/msg/Header"](index, t["builtin_interfaces/msg/Time"](sec, nsec), frame)

    def stream(items, rank):
        for i, item in enumerate(items):
            yield item.timestamp_ns, rank, i, item

    destination.parent.mkdir(parents=True, exist_ok=True)
    try:
        with Writer(destination) as writer:
            names = ("/imu0", "/cam0/image_raw", "/cam1/image_raw")
            types = ("sensor_msgs/msg/Imu", "sensor_msgs/msg/Image", "sensor_msgs/msg/Image")
            connections = [writer.add_connection(n, k, typestore=store) for n, k in zip(names, types)]
            for stamp, rank, i, item in heapq.merge(stream(samples, 0), stream(left, 1), stream(right, 2)):
                if rank == 0:
                    cov = np.zeros(9, dtype=np.float64)
                    unknown_orientation = cov.copy()
                    unknown_orientation[0] = -1.
                    vector = t["geometry_msgs/msg/Vector3"]
                    message = t[types[rank]](
                        header(i, stamp, "imu0"), t["geometry_msgs/msg/Quaternion"](0., 0., 0., 1.),
                        unknown_orientation, vector(*map(float, item.angular_velocity_rad_s)), cov,
                        vector(*map(float, item.linear_acceleration_m_s2)), cov,
                    )
                else:
                    with Image.open(item.image_path) as image:
                        if image.mode != "L":
                            raise ValueError(f"expected unmodified 8-bit grayscale image: {item.image_path}")
                        pixels = np.asarray(image, dtype=np.uint8).copy()
                    height, width = pixels.shape
                    message = t[types[rank]](
                        header(i, stamp, f"cam{rank-1}"), height, width, "mono8", 0,
                        width, pixels.reshape(-1),
                    )
                writer.write(connections[rank], stamp, store.serialize_ros1(message, types[rank]))
    except Exception:
        destination.unlink(missing_ok=True)
        raise
    return {"schema_version": "SHIELD_VIO_ASL_ROS1_SENSOR_REPLAY_V1",
            "confirmatory": False, "ground_truth_in_bag": False,
            "bag_sha256": sha(destination), "camera_pairs": len(left), "imu_samples": len(samples),
            "stereo_pairing": pairing,
            "first_imu_ns": samples[0].timestamp_ns, "last_imu_ns": samples[-1].timestamp_ns,
            "timestamp_policy": "bag time equals sensor header time; original recorder arrival times unavailable",
            "source_receipt_sha256": sha(source / "development_acquisition_receipt.json")
                if (source / "development_acquisition_receipt.json").is_file() else None}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--receipt", type=Path, required=True)
    args = parser.parse_args()
    result = build_bag(args.source, args.output)
    args.receipt.parent.mkdir(parents=True, exist_ok=True)
    args.receipt.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
