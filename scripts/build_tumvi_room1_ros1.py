"""Verified TUM-VI room1 sensor-only ROS1 replay; no reference poses in bag."""
from __future__ import annotations

import argparse
import csv
import hashlib
import heapq
import io
import json
import tarfile
from pathlib import Path, PurePosixPath

import numpy as np
from PIL import Image

from scripts.audit_tumvi_room1 import (
    fetch_archive, select_development_room, pinned_openvins_calibration, read_metadata, audit,
)
from scripts.build_euroc_stereo_ros1_bag import sha

SOURCE_SHA = "20354392eab5cc82c9770ed29cf0130c5acce0db54a257571499008fb34c398f"
SOURCE_HASHES = {"room1": SOURCE_SHA,
                 "room2": "70343c5bbd9d674d0a2790bf934ee7d9cc08c1dea7cd77747a5557e4c94973f6",
                 "room3": "66ff297e6600e882277d21e21af5ec9fb33864ec0b759dcc0b629cf551a3c824",
                 "room4": "2c3633407693988cf24faef5f874cba08bbc3c2d2ec1168c86b6da55ae9f2e68"}


def require_source_hash(sequence, observed):
    if sequence not in SOURCE_HASHES or observed != SOURCE_HASHES[sequence]:
        raise ValueError("archive SHA differs from reviewed development source")


def rows(data):
    return [r for r in csv.reader(io.StringIO(data.decode("utf-8-sig")))
            if r and not r[0].strip().startswith("#")]


def camera_index(data):
    out = []
    for r in rows(data):
        if len(r) != 2:
            raise ValueError("unexpected camera CSV layout")
        stamp, name = int(r[0]), r[1].strip()
        if name != PurePosixPath(name).name or not name.endswith(".png"):
            raise ValueError("unsafe or unexpected image filename")
        out.append((stamp, name))
    if not out or any(a[0] >= b[0] for a, b in zip(out, out[1:])):
        raise ValueError("invalid camera timestamps")
    if len({n for _, n in out}) != len(out):
        raise ValueError("duplicate camera filename")
    return out


def mono8(data):
    """Fixed mapping of unsigned 16-bit pixel code to its high byte."""
    with Image.open(io.BytesIO(data)) as im:
        if im.format != "PNG" or im.mode not in ("I;16", "I;16B", "I;16L", "I"):
            raise ValueError("expected 16-bit grayscale PNG")
        p = np.asarray(im)
        if p.shape != (512, 512) or not np.issubdtype(p.dtype, np.integer):
            raise ValueError("unexpected image shape or dtype")
        if np.any(p < 0) or np.any(p > 65535):
            raise ValueError("pixel code out of range")
        return (p.astype(np.uint16) >> 8).astype(np.uint8)


def build(archive_path, metadata, destination):
    from rosbags.rosbag1 import Writer
    from rosbags.typesys import Stores, get_typestore

    left, right = (camera_index(metadata[f"cam{i}/data.csv"]) for i in range(2))
    if [t for t, _ in left] != [t for t, _ in right]:
        raise ValueError("stereo timestamps are not exactly paired")
    imu = [(int(r[0]), tuple(map(float, r[1:]))) for r in rows(metadata["imu0/data.csv"])]
    if not imu or any(len(v) != 6 or not np.isfinite(v).all() for _, v in imu):
        raise ValueError("invalid IMU samples")
    if any(a[0] >= b[0] for a, b in zip(imu, imu[1:])):
        raise ValueError("invalid IMU timestamps")
    store = get_typestore(Stores.ROS1_NOETIC)
    types = ("sensor_msgs/msg/Imu", "sensor_msgs/msg/Image", "sensor_msgs/msg/Image")
    names = ("/imu0", "/cam0/image_raw", "/cam1/image_raw")
    t = store.types

    def header(i, stamp, frame):
        sec, ns = divmod(stamp, 1_000_000_000)
        return t["std_msgs/msg/Header"](i, t["builtin_interfaces/msg/Time"](sec, ns), frame)

    def stream(items, rank):
        for i, (stamp, payload) in enumerate(items):
            yield stamp, rank, i, payload

    digest = [hashlib.sha256(), hashlib.sha256()]
    with tarfile.open(archive_path, "r:*") as archive:
        images = {}
        for m in archive:
            parts = PurePosixPath(m.name).parts
            if len(parts) < 4 or parts[-4] != "mav0" or parts[-3] not in ("cam0", "cam1") or parts[-2] != "data":
                continue
            key = (parts[-3], parts[-1])
            if not m.isfile() or ".." in parts or PurePosixPath(m.name).is_absolute() or key in images or m.size > 2*1024**2:
                raise ValueError("unsafe or duplicate image member")
            images[key] = m
        expected = {(f"cam{i}", n) for i, seq in enumerate((left, right)) for _, n in seq}
        if set(images) != expected:
            raise ValueError("archive images do not match both CSV indexes")
        try:
            with Writer(destination) as writer:
                conns = [writer.add_connection(n, k, typestore=store) for n, k in zip(names, types)]
                for stamp, rank, i, payload in heapq.merge(stream(imu, 0), stream(left, 1), stream(right, 2)):
                    if rank == 0:
                        cov = np.zeros(9, dtype=np.float64)
                        orientation_cov = cov.copy()
                        orientation_cov[0] = -1.
                        vector = t["geometry_msgs/msg/Vector3"]
                        msg = t[types[rank]](header(i, stamp, "imu0"),
                            t["geometry_msgs/msg/Quaternion"](0., 0., 0., 1.), orientation_cov,
                            vector(*payload[:3]), cov, vector(*payload[3:]), cov)
                    else:
                        with archive.extractfile(images[(f"cam{rank-1}", payload)]) as handle:
                            pixels = mono8(handle.read())
                        digest[rank-1].update(pixels.tobytes())
                        msg = t[types[rank]](header(i, stamp, f"cam{rank-1}"),
                            512, 512, "mono8", 0, 512, pixels.reshape(-1))
                    writer.write(conns[rank], stamp, store.serialize_ros1(msg, types[rank]))
        except Exception:
            destination.unlink(missing_ok=True)
            raise
    return {"camera_pairs": len(left), "imu_samples": len(imu), "bag_sha256": sha(destination),
            "camera_pixel_sha256": [d.hexdigest() for d in digest],
            "first_camera_ns": left[0][0], "last_camera_ns": left[-1][0],
            "image_conversion": "uint16 >> 8; no per-frame normalization or photometric correction",
            "timestamp_policy": "bag time equals sensor header time", "ground_truth_in_bag": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sequence", choices=tuple(SOURCE_HASHES), default="room1")
    parser.add_argument("--inventory", type=Path, required=True)
    parser.add_argument("--calibration-dir", type=Path, required=True)
    parser.add_argument("--bag", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    args.bag.parent.mkdir(parents=True, exist_ok=True)
    if args.bag.exists():
        raise FileExistsError(args.bag)
    row, inv = select_development_room(args.inventory, args.sequence)
    source = args.bag.parent / row["archive_name"]
    try:
        hashes = fetch_archive(row, source, sequence=args.sequence)
        require_source_hash(args.sequence, hashes["archive_sha256"])
        selected = read_metadata(source, external_calibration=True)
        calib, prov = pinned_openvins_calibration(args.calibration_dir)
        if set(selected) & set(calib):
            raise ValueError("unexpected native calibration")
        selected.update(calib)
        metadata = audit(selected)
        result = {"sequence": args.sequence, "role": "development_smoke_only",
                  "source": hashes, "calibration": prov, "metadata": metadata,
                  "confirmatory": False, "training_authorized": False, "test_partition_loaded": False}
        (args.output / "source_receipt.json").write_text(json.dumps(result, indent=2) + "\n")
        result.update(build(source, selected, args.bag))
        (args.output / "bag_receipt.json").write_text(json.dumps(result, indent=2) + "\n")
        print(json.dumps(result, indent=2))
    except Exception as exc:
        (args.output / "failure.json").write_text(json.dumps({"error": str(exc), "type": type(exc).__name__}) + "\n")
        raise
    finally:
        source.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
