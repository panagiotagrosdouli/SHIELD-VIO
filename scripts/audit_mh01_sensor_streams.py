"""Compare MH01 sensor content, header clocks and recorded arrival clocks."""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
from pathlib import Path

from scripts.build_euroc_stereo_ros1_bag import sha
from scripts.convert_euroc_rosbag import _image_array, _stamp_ns
from scripts.preflight_mh01_stereo_source import PINNED_SHA

TOPICS = ("/imu0", "/cam0/image_raw", "/cam1/image_raw")


def summarize(records):
    """Streaming ordered per-topic digests; preserve record/header clock differences."""
    accum = {}
    for topic, recorded, header, payload in records:
        if topic not in TOPICS:
            raise ValueError("unexpected sensor topic")
        if topic not in accum:
            accum[topic] = dict(count=0, first_header_ns=header, first_record_ns=recorded,
                                last_header_ns=None, last_record_ns=None,
                                min_record_minus_header_ns=None, max_record_minus_header_ns=None,
                                headers=hashlib.sha256(), records=hashlib.sha256(),
                                content=hashlib.sha256())
        a = accum[topic]
        if a["last_header_ns"] is not None and header <= a["last_header_ns"]:
            raise ValueError("non-increasing sensor header")
        delta = recorded - header
        a["count"] += 1
        a["last_header_ns"], a["last_record_ns"] = header, recorded
        for key, op in (("min_record_minus_header_ns", min), ("max_record_minus_header_ns", max)):
            a[key] = delta if a[key] is None else op(a[key], delta)
        a["headers"].update(struct.pack("<q", header))
        a["records"].update(struct.pack("<q", recorded))
        a["content"].update(struct.pack("<qQ", header, len(payload)) + payload)
    if set(accum) != set(TOPICS):
        raise ValueError("missing sensor stream")
    return {topic: {k: v.hexdigest() if k in ("headers", "records", "content") else v
                    for k, v in a.items()} for topic, a in accum.items()}


def records(path):
    from rosbags.highlevel import AnyReader
    with AnyReader([path]) as reader:
        connections = [c for c in reader.connections if c.topic in TOPICS]
        if len(connections) != 3 or {c.topic for c in connections} != set(TOPICS):
            raise ValueError("exactly one connection per sensor required")
        for conn, recorded, raw in reader.messages(connections=connections):
            msg = reader.deserialize(raw, conn.msgtype)
            header = _stamp_ns(msg.header)
            if conn.topic == "/imu0":
                w, a = msg.angular_velocity, msg.linear_acceleration
                payload = struct.pack("<6d", w.x, w.y, w.z, a.x, a.y, a.z)
            else:
                pixels = _image_array(msg)
                if pixels.ndim != 2:
                    raise ValueError("expected grayscale EuRoC image")
                payload = struct.pack("<2I", *pixels.shape) + pixels.tobytes()
            yield conn.topic, recorded, header, payload


def sensor_only_copy(source, destination):
    """Retain original sensor ROS1 bytes and recorded times, omit every other topic."""
    from rosbags.rosbag1 import Reader, Writer
    if destination.exists():
        raise FileExistsError(destination)
    with Reader(source) as reader, Writer(destination) as writer:
        connections = [c for c in reader.connections if c.topic in TOPICS]
        if len(connections) != 3 or {c.topic for c in connections} != set(TOPICS):
            raise ValueError("unexpected original sensor connections")
        mapped = {c.id: writer.add_connection(
            c.topic, c.msgtype, msgdef=c.msgdef.data, md5sum=c.digest,
            callerid=c.ext.callerid, latching=c.ext.latching) for c in connections}
        for c, stamp, raw in reader.messages(connections=connections):
            writer.write(mapped[c.id], stamp, raw)


def audit(source, reconstructed, filtered):
    if sha(source) != PINNED_SHA:
        raise ValueError("unexpected MH01 source bytes")
    sensor_only_copy(source, filtered)
    original = summarize(records(source))
    copied = summarize(records(filtered))
    rebuilt = summarize(records(reconstructed))
    if original != copied:
        raise ValueError("sensor-only copy changed observed stream")
    from rosbags.highlevel import AnyReader
    with AnyReader([filtered]) as reader:
        if {c.topic for c in reader.connections} != set(TOPICS):
            raise ValueError("non-sensor topic in original replay input")
    with AnyReader([reconstructed]) as reader:
        if {c.topic for c in reader.connections} != set(TOPICS):
            raise ValueError("non-sensor topic in reconstructed replay input")
    comparison = {topic: {k: original[topic][k] == rebuilt[topic][k]
                          for k in ("count", "headers", "records", "content")} for topic in TOPICS}
    return {"sequence": "MH_01_easy", "split": "train",
            "source_sha256": PINNED_SHA, "filtered_sha256": sha(filtered),
            "reconstructed_sha256": sha(reconstructed),
            "original": original, "filtered": copied, "reconstructed": rebuilt,
            "comparison": comparison, "original_copy_equivalent": True,
            "confirmatory": False, "training_authorized": False, "test_partition_loaded": False,
            "claim_boundary": "Decoded pixels and six IMU channels, sensor header and recorded times only; not full ROS metadata equivalence."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "reconstructed", "filtered", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    args.output.write_text(json.dumps(audit(args.source, args.reconstructed, args.filtered), indent=2) + "\n")


if __name__ == "__main__":
    main()
