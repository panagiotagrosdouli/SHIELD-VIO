"""Fixed gyro-only step stresses on two verified TUM-VI development recordings."""
from __future__ import annotations

import argparse
from dataclasses import replace
import hashlib
import json
from pathlib import Path
import numpy as np

from scripts.build_euroc_stereo_ros1_bag import sha
from scripts.build_tumvi_room1_ros1 import SOURCE_HASHES
from scripts.convert_euroc_rosbag import _stamp_ns
from scripts.perturb_tumvi_visual_bag import CAMERAS, IMU, START_NS, STOP_NS, update_hash

ROOMS = {
    "room1": (1520530308199447626, 2821, 28122,
              ("afa1efe85b7d21a71aafc7e42ed6e04c211bab7402c8e0b9db110223d47f4bd7",
               "fe06b670168db7673c10080c5ceded5ff88de2e958aeb612c5d85946f3500173")),
    "room2": (1520530731400018325, 2882, 28732,
              ("75790f99811123a27d78fa52db7a0b2990ef2ebfcce52b5746dac23cb33db590",
               "2de0becd074fd228671653bbb0d853c9338a6c3fb6bbd69e6b5def6de2b58c9f")),
}
# Engineering stress magnitudes, not estimated field failure distributions.
CONDITIONS = {"gyro_step_low": .05, "gyro_step_high": .20}


def gyro_step(omega, stamp, condition, origin):
    if condition not in CONDITIONS:
        raise ValueError("unknown gyro stress")
    x = np.asarray(omega, dtype=float)
    if x.shape != (3,) or not np.isfinite(x).all():
        raise ValueError("invalid angular velocity")
    y = x.copy()
    active = START_NS <= int(stamp)-int(origin) < STOP_NS
    if active:
        y[2] += CONDITIONS[condition]
    return y, active


def verify_identity(source, receipt):
    seq = receipt.get("sequence")
    if seq not in ROOMS:
        raise ValueError("unregistered development recording")
    origin, nc, ni, pixels = ROOMS[seq]
    if (receipt["source"]["archive_sha256"] != SOURCE_HASHES[seq]
        or receipt["ground_truth_in_bag"] is not False
        or receipt["training_authorized"] is not False
        or receipt["test_partition_loaded"] is not False
        or receipt["first_camera_ns"] != origin
        or receipt["camera_pairs"] != nc or receipt["imu_samples"] != ni
        or tuple(receipt["camera_pixel_sha256"]) != pixels
        or sha(source) != receipt["bag_sha256"]):
        raise ValueError("source bag provenance mismatch")
    return seq, origin, nc, ni, pixels


def perturb(source, dest, condition, receipt):
    from rosbags.rosbag1 import Reader, Writer
    from rosbags.typesys import Stores, get_typestore

    if condition not in CONDITIONS or dest.exists() or source.resolve() == dest.resolve():
        raise ValueError("invalid condition or destination")
    seq, origin, nc, ni, pixels = verify_identity(source, receipt)
    store = get_typestore(Stores.ROS1_NOETIC)
    names = (*CAMERAS, IMU)
    expected = {CAMERAS[0]: "sensor_msgs/msg/Image", CAMERAS[1]: "sensor_msgs/msg/Image",
                IMU: "sensor_msgs/msg/Imu"}
    source_hash = {n: hashlib.sha256() for n in names}
    output_hash = {n: hashlib.sha256() for n in names}
    source_pixels = {n: hashlib.sha256() for n in CAMERAS}
    counts = dict.fromkeys(names, 0)
    times = {n: [] for n in names}
    changed = 0
    delta_max_error = 0.
    try:
        with Reader(source) as reader, Writer(dest) as writer:
            if len(reader.connections) != 3 or {c.topic:c.msgtype for c in reader.connections} != expected:
                raise ValueError("unexpected source connections")
            conns = {c.topic:writer.add_connection(c.topic,c.msgtype,typestore=store)
                     for c in reader.connections}
            for c,t,raw in reader.messages():
                n = c.topic
                counts[n] += 1
                times[n].append(t)
                update_hash(source_hash[n], t, raw)
                msg = store.deserialize_ros1(raw,c.msgtype)
                if _stamp_ns(msg.header) != t:
                    raise ValueError("record/header clocks disagree")
                out = raw
                if n in CAMERAS:
                    if msg.encoding != "mono8" or (msg.height,msg.width,msg.step) != (512,512,512):
                        raise ValueError("unexpected image format")
                    source_pixels[n].update(np.asarray(msg.data).tobytes())
                else:
                    g = msg.angular_velocity
                    before = np.array([g.x,g.y,g.z])
                    after,active = gyro_step(before,t,condition,origin)
                    if active:
                        out = store.serialize_ros1(replace(msg, angular_velocity=replace(g,z=float(after[2]))),c.msgtype)
                        # Confirm the delivered wire-format message changes only the
                        # requested field; restore it and demand byte-exact equality.
                        check = store.deserialize_ros1(out,c.msgtype)
                        actual = np.array([check.angular_velocity.x,check.angular_velocity.y,check.angular_velocity.z])
                        error = float(np.max(np.abs(actual-before-np.array([0.,0.,CONDITIONS[condition]]))))
                        delta_max_error = max(delta_max_error,error)
                        restored = replace(check,angular_velocity=replace(check.angular_velocity,z=float(g.z)))
                        if error>1e-12 or bytes(store.serialize_ros1(restored,c.msgtype)) != bytes(raw):
                            raise ValueError("unexpected IMU payload change")
                        changed += 1
                writer.write(conns[n],t,out)
                update_hash(output_hash[n],t,out)
        if counts != {CAMERAS[0]:nc,CAMERAS[1]:nc,IMU:ni} or times[CAMERAS[0]] != times[CAMERAS[1]]:
            raise ValueError("unexpected source grid")
        if any(any(b<=a for a,b in zip(ts,ts[1:])) for ts in times.values()):
            raise ValueError("invalid timestamps")
        if tuple(source_pixels[n].hexdigest() for n in CAMERAS) != pixels:
            raise ValueError("source image digest mismatch")
        if seq == "room1" and source_hash[IMU].hexdigest() != "e36f08b02b9cdd897e220661ed97e500aa5dd75e2195d17144dced4e62f06698":
            raise ValueError("room1 nominal IMU hash mismatch")
        if not changed or changed != sum(origin+START_NS<=t<origin+STOP_NS for t in times[IMU]):
            raise ValueError("fault delivery count mismatch")
        verified = {n:hashlib.sha256() for n in names}
        read_times = {n:[] for n in names}
        with Reader(dest) as reader:
            for c,t,raw in reader.messages():
                read_times[c.topic].append(t)
                update_hash(verified[c.topic],t,raw)
        if read_times != times or any(verified[n].digest()!=output_hash[n].digest() for n in names):
            raise ValueError("output readback mismatch")
        if any(verified[n].digest()!=source_hash[n].digest() for n in CAMERAS):
            raise ValueError("camera bytes changed")
    except Exception:
        dest.unlink(missing_ok=True)
        raise
    return {"sequence":seq,"condition":condition,"start_ns":origin+START_NS,
        "end_ns_exclusive":origin+STOP_NS,"gyro_z_step_rad_s":CONDITIONS[condition],
        "changed_imu_samples":changed,"maximum_delta_error_rad_s":delta_max_error,
        "message_counts":counts,"source_bag_sha256":receipt["bag_sha256"],
        "output_bag_sha256":sha(dest),"input_imu_sha256":source_hash[IMU].hexdigest(),
        "output_imu_sha256":verified[IMU].hexdigest(),
        "camera_payloads_unchanged":True,"accelerometer_unchanged":True,
        "timestamps_unchanged":True,"outside_episode_imu_unchanged":True,
        "output_readback_verified":True,"ground_truth_in_bag":False,
        "predictor_input":False,"confirmatory":False,"training_authorized":False,
        "test_partition_loaded":False}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ("input","receipt","output","report"):
        p.add_argument("--"+n,type=Path,required=True)
    p.add_argument("--condition",choices=tuple(CONDITIONS),required=True)
    a=p.parse_args()
    result=perturb(a.input,a.output,a.condition,json.loads(a.receipt.read_text()))
    a.report.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    print(json.dumps(result,indent=2,allow_nan=False))


if __name__=="__main__":
    main()
