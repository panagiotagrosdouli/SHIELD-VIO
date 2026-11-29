#!/usr/bin/env python3
"""Replace only ROS1 IMU measurements with a matching degraded ASL stream."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from shield_vio.datasets.euroc import read_imu_samples
from scripts.convert_euroc_rosbag import _stamp_ns


def rewrite_bag(source: Path, destination: Path, sequence: Path) -> dict:
    from rosbags.rosbag1 import Reader, Writer
    from rosbags.typesys import Stores, get_typestore

    samples = {s.timestamp_ns: s for s in read_imu_samples(sequence)}
    store = get_typestore(Stores.ROS1_NOETIC)
    seen = set()
    changed = 0
    if destination.exists() or source.resolve() == destination.resolve():
        raise ValueError("destination must be a new bag")
    destination.parent.mkdir(parents=True, exist_ok=True)
    try:
        with Reader(source) as reader, Writer(destination) as writer:
            mapping = {
                c.id: writer.add_connection(
                    c.topic, c.msgtype, msgdef=c.msgdef.data, md5sum=c.digest,
                    callerid=c.ext.callerid, latching=c.ext.latching,
                )
                for c in reader.connections
            }
            for connection, timestamp, raw in reader.messages():
                if connection.topic == "/imu0":
                    message = store.deserialize_ros1(raw, connection.msgtype)
                    stamp = _stamp_ns(message.header)
                    if stamp not in samples or stamp in seen:
                        raise ValueError("bag and ASL IMU timestamps must match uniquely")
                    seen.add(stamp)
                    sample = samples[stamp]
                    before = (message.angular_velocity.x, message.angular_velocity.y,
                              message.angular_velocity.z, message.linear_acceleration.x,
                              message.linear_acceleration.y, message.linear_acceleration.z)
                    after = (*sample.angular_velocity_rad_s, *sample.linear_acceleration_m_s2)
                    if before != after:
                        changed += 1
                        (message.angular_velocity.x, message.angular_velocity.y,
                         message.angular_velocity.z, message.linear_acceleration.x,
                         message.linear_acceleration.y, message.linear_acceleration.z) = map(float, after)
                        raw = store.serialize_ros1(message, connection.msgtype)
                writer.write(mapping[connection.id], timestamp, raw)
            if seen != set(samples) or not changed:
                raise ValueError("IMU stream mismatch or no actual perturbation")
    except Exception:
        destination.unlink(missing_ok=True)
        raise

    def sha(path):
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()

    return {"confirmatory": False, "source_bag_sha256": sha(source),
            "degraded_bag_sha256": sha(destination),
            "degraded_imu_sha256": sha(sequence / "mav0/imu0/data.csv"),
            "imu_samples": len(seen), "changed_messages": changed}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--sequence-root", type=Path, required=True)
    parser.add_argument("--receipt", type=Path, required=True)
    args = parser.parse_args()
    result = rewrite_bag(args.source, args.output, args.sequence_root)
    args.receipt.write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
