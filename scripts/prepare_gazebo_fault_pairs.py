"""Matched fault inputs from pinned Gazebo rendered sensors, not new physical trajectories."""
from __future__ import annotations

import argparse
import csv
import hashlib
import itertools
import json
import shutil
from pathlib import Path

import numpy as np
from PIL import Image

from scripts.build_euroc_stereo_ros1_bag import build_bag
from scripts.prepare_gazebo_openvins_replay import prepare
from shield_vio.simulation.degradation import DegradationSpec, degrade_imu

START_NS = 7_000_000_000
END_NS = 11_000_000_000
CONDITIONS = ("blackout", "imu_bias_drift")
BIAS = DegradationSpec("bias_drift", 7.0, 4.0, 0.6, 17)
CAMERAS = {"/cam0/image_raw", "/cam1/image_raw"}


def expected_change(condition, topic, relative_ns):
    if not START_NS <= relative_ns < END_NS:
        return False
    if condition == "blackout":
        return topic in CAMERAS
    if condition == "imu_bias_drift":
        return topic == "/imu0" and relative_ns > START_NS
    raise ValueError("unregistered condition")


def inject(asl, condition, origin):
    if condition not in CONDITIONS:
        raise ValueError("unregistered condition")
    if condition == "blackout":
        for cam in ("cam0", "cam1"):
            directory = asl / "mav0" / cam / "data"
            for path in directory.glob("*.png"):
                t = int(path.stem) - origin
                if START_NS <= t < END_NS:
                    with Image.open(path) as image:
                        if image.mode != "L":
                            raise ValueError("expected mono8")
                        shape = image.size
                    Image.new("L", shape, 0).save(path)
    else:
        path = asl / "mav0/imu0/data.csv"
        with path.open() as stream:
            rows = list(csv.reader(stream))
        for row in rows[1:]:
            t = int(row[0]) - origin
            if START_NS <= t < END_NS:
                g = np.array(row[1:4], dtype=float)
                a = np.array(row[4:7], dtype=float)
                ap, gp, valid = degrade_imu(a, g, t * 1e-9, BIAS)
                if not valid:
                    raise ValueError("unexpected dropped IMU")
                if t > START_NS:
                    row[1:] = [repr(float(v)) for v in (*gp, *ap)]
        with path.open("w", newline="") as stream:
            csv.writer(stream).writerows(rows)


def audit_bags(clean, degraded, condition, origin):
    from rosbags.rosbag1 import Reader
    from rosbags.typesys import Stores, get_typestore

    store = get_typestore(Stores.ROS1_NOETIC)
    counts, changed = {}, {}
    before, during, after = 0, 0, 0
    digest = hashlib.sha256()
    with Reader(clean) as a, Reader(degraded) as b:
        for x, y in itertools.zip_longest(a.messages(), b.messages()):
            if x is None or y is None:
                raise ValueError("message count mismatch")
            ca, ta, ra = x
            cb, tb, rb = y
            if (ca.topic, ca.msgtype, ta) != (cb.topic, cb.msgtype, tb):
                raise ValueError("message support/order changed")
            topic = ca.topic
            if topic not in CAMERAS | {"/imu0"}:
                raise ValueError("non-sensor topic")
            relative = ta - origin
            counts[topic] = counts.get(topic, 0) + 1
            should_change = expected_change(condition, topic, relative)
            if (ra != rb) != should_change:
                raise ValueError(f"unexpected message difference: {topic} {ta}")
            if should_change:
                changed[topic] = changed.get(topic, 0) + 1
                aa, bb = (store.deserialize_ros1(raw, ca.msgtype) for raw in (ra, rb))
                if (aa.header.stamp.sec, aa.header.stamp.nanosec, aa.header.frame_id) != (
                        bb.header.stamp.sec, bb.header.stamp.nanosec, bb.header.frame_id):
                    raise ValueError("header changed")
                if topic in CAMERAS:
                    if (aa.height, aa.width, aa.encoding, aa.step) != (bb.height, bb.width, bb.encoding, bb.step):
                        raise ValueError("image geometry changed")
                    if np.any(bb.data):
                        raise ValueError("blackout image is not black")
                else:
                    def vec(msg):
                        g, a = msg.angular_velocity, msg.linear_acceleration
                        return np.array([a.x, a.y, a.z]), np.array([g.x, g.y, g.z])
                    a0, g0 = vec(aa)
                    a1, g1 = vec(bb)
                    ea, eg, valid = degrade_imu(a0, g0, relative * 1e-9, BIAS)
                    if not valid or not np.array_equal(a1, ea) or not np.array_equal(g1, eg):
                        raise ValueError("IMU fault values disagree with registered model")
            if relative < START_NS:
                before += 1
            elif relative < END_NS:
                during += 1
            else:
                after += 1
            digest.update(f"{topic},{ta}\n".encode())
    if counts != {"/imu0": 3593, "/cam0/image_raw": 360, "/cam1/image_raw": 360}:
        raise ValueError("unexpected bag inventory")
    expected = {"/cam0/image_raw": 80, "/cam1/image_raw": 80} if condition == "blackout" else {"/imu0": 799}
    if changed != expected or not all((before, during, after)):
        raise ValueError("unexpected fault support")
    return {"message_counts": counts, "changed_messages": changed,
            "pre_fault_messages_identical": before, "post_fault_messages_identical": after,
            "messages_during_fault": during, "timestamp_topic_digest": digest.hexdigest(),
            "unchanged_serialized_messages": sum(counts.values()) - sum(changed.values())}


def run(source, output):
    clean = output / "clean"
    prepare(source, clean)
    origin = json.loads((source / "capture/capture_manifest.json").read_text())["exact_pair_timestamps_ns"][0]
    report = {"schema": "SHIELD_VIO_GAZEBO_FAULT_INPUTS_V1", "source_first_camera_ns": origin,
              "fault_start_relative_ns": START_NS, "fault_end_relative_ns": END_NS,
              "blackout_semantics": "zero pixels, preserve packets and timestamps",
              "imu_bias": BIAS.manifest(), "conditions": {}, "simulated": True,
              "estimator_run": False, "training_authorized": False, "ground_truth_in_bag": False}
    for condition in CONDITIONS:
        dest = output / condition
        asl = dest / "sensor_asl"
        shutil.copytree(clean / "sensor_asl", asl)
        inject(asl, condition, origin)
        receipt = build_bag(asl, dest / "sensor.bag")
        report["conditions"][condition] = {
            "bag": receipt, "audit": audit_bags(clean / "sensor.bag", dest / "sensor.bag", condition, origin)}
        # Only the bag and receipt are retained; reference poses never enter this directory.
        shutil.rmtree(asl)
    shutil.rmtree(clean / "sensor_asl")
    (output / "fault_pair_manifest.json").write_text(json.dumps(report, indent=2, allow_nan=False))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    run(a.source, a.output)
