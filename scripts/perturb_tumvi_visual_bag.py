"""Fixed exploratory visual stress episodes on a verified room1 sensor-only bag."""
from __future__ import annotations

import argparse
from dataclasses import replace
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

from scripts.build_euroc_stereo_ros1_bag import sha
from scripts.convert_euroc_rosbag import _stamp_ns

CAMERAS = ("/cam0/image_raw", "/cam1/image_raw")
IMU = "/imu0"
KINDS = ("blackout", "dim", "blur")
START_NS = 40_000_000_000
STOP_NS = 48_000_000_000
ORIGIN_NS = 1520530308199447626
SOURCE_SHA = "20354392eab5cc82c9770ed29cf0130c5acce0db54a257571499008fb34c398f"
PIXEL_SHA = ("afa1efe85b7d21a71aafc7e42ed6e04c211bab7402c8e0b9db110223d47f4bd7",
             "fe06b670168db7673c10080c5ceded5ff88de2e958aeb612c5d85946f3500173")


def transform_pixels(pixels, stamp, condition, *, origin=ORIGIN_NS):
    if condition not in KINDS:
        raise ValueError("unregistered visual condition")
    p = np.asarray(pixels)
    if p.dtype != np.uint8 or p.shape != (512,512):
        raise ValueError("expected 512x512 mono8 frame")
    if not START_NS <= int(stamp)-origin < STOP_NS:
        return p.copy(), False
    if condition == "blackout":
        return np.zeros_like(p), True
    if condition == "dim":
        return (p.astype(np.uint16)//8).astype(np.uint8), True
    # Fixed 5-pixel Gaussian smoothing in image coordinates, not physical motion blur.
    return np.asarray(Image.fromarray(p).filter(ImageFilter.GaussianBlur(radius=5))).copy(), True


def update_hash(h, timestamp, raw):
    h.update(int(timestamp).to_bytes(8,"little"))
    h.update(len(raw).to_bytes(8,"little"))
    h.update(raw)


def perturb(source, dest, condition, receipt):
    from rosbags.rosbag1 import Reader, Writer
    from rosbags.typesys import Stores, get_typestore

    if condition not in KINDS or dest.exists() or source.resolve()==dest.resolve():
        raise ValueError("unregistered condition or unsafe output path")
    if (receipt["sequence"]!="room1" or receipt["source"]["archive_sha256"]!=SOURCE_SHA
        or receipt["ground_truth_in_bag"] is not False or receipt["first_camera_ns"]!=ORIGIN_NS
        or tuple(receipt["camera_pixel_sha256"])!=PIXEL_SHA or receipt["camera_pairs"]!=2821
        or receipt["imu_samples"]!=28122 or sha(source)!=receipt["bag_sha256"]):
        raise ValueError("unexpected clean bag provenance")
    store=get_typestore(Stores.ROS1_NOETIC)
    counts={n:0 for n in (*CAMERAS,IMU)}
    active={n:0 for n in CAMERAS}
    changed={n:0 for n in CAMERAS}
    original_pixels={n:hashlib.sha256() for n in CAMERAS}
    output_hash={n:hashlib.sha256() for n in counts}
    input_imu=hashlib.sha256()
    stamps={n:[] for n in counts}
    try:
        with Reader(source) as reader, Writer(dest) as writer:
            expected={CAMERAS[0]:"sensor_msgs/msg/Image",CAMERAS[1]:"sensor_msgs/msg/Image",IMU:"sensor_msgs/msg/Imu"}
            if len(reader.connections)!=3 or {c.topic:c.msgtype for c in reader.connections}!=expected:
                raise ValueError("unexpected input connections")
            conns={c.topic:writer.add_connection(c.topic,c.msgtype,typestore=store) for c in reader.connections}
            for c,t,raw in reader.messages():
                n=c.topic
                counts[n]+=1
                stamps[n].append(t)
                out=raw
                if n==IMU:
                    update_hash(input_imu,t,raw)
                else:
                    msg=store.deserialize_ros1(raw,c.msgtype)
                    if (_stamp_ns(msg.header)!=t or msg.encoding!="mono8" or
                        (msg.height,msg.width,msg.step)!=(512,512,512) or len(msg.data)!=512*512):
                        raise ValueError("unexpected input image format")
                    p=np.asarray(msg.data).reshape(512,512)
                    original_pixels[n].update(p.tobytes())
                    new,on=transform_pixels(p,t,condition)
                    if on:
                        active[n]+=1
                        changed[n]+=int(not np.array_equal(new,p))
                        out=store.serialize_ros1(replace(msg,data=new.reshape(-1)),c.msgtype)
                writer.write(conns[n],t,out)
                update_hash(output_hash[n],t,out)
        if counts!={CAMERAS[0]:2821,CAMERAS[1]:2821,IMU:28122} or stamps[CAMERAS[0]]!=stamps[CAMERAS[1]]:
            raise ValueError("unexpected input count or stereo pairing")
        if any(any(b<=a for a,b in zip(ts,ts[1:])) for ts in stamps.values()):
            raise ValueError("input timestamp order invalid")
        if tuple(original_pixels[n].hexdigest() for n in CAMERAS)!=PIXEL_SHA:
            raise ValueError("clean pixel hashes disagree with archived nominal run")
        if not all(active[n]>0 and changed[n]>0 for n in CAMERAS) or active[CAMERAS[0]]!=active[CAMERAS[1]]:
            raise ValueError("fault delivery not verified")
        # Independent reread confirms output message bytes and record clocks.
        verified={n:hashlib.sha256() for n in counts}
        read_counts=dict.fromkeys(counts,0)
        with Reader(dest) as reader:
            for c,t,raw in reader.messages():
                update_hash(verified[c.topic],t,raw)
                read_counts[c.topic]+=1
        if read_counts!=counts or any(verified[n].digest()!=output_hash[n].digest() for n in counts):
            raise ValueError("output readback mismatch")
        if verified[IMU].digest()!=input_imu.digest():
            raise ValueError("IMU stream changed")
    except Exception:
        dest.unlink(missing_ok=True)
        raise
    return {"sequence":"room1","condition":condition,"start_ns":ORIGIN_NS+START_NS,
            "end_ns_exclusive":ORIGIN_NS+STOP_NS,"source_bag_sha256":receipt["bag_sha256"],
            "output_bag_sha256":sha(dest),"message_counts":counts,"active_frames":active,
            "changed_frames":changed,"imu_timestamp_payload_sha256":input_imu.hexdigest(),
            "imu_unchanged":True,"outside_episode_camera_messages_copied":True,
            "output_readback_verified":True,"ground_truth_in_bag":False,
            "confirmatory":False,"training_authorized":False,"predictor_input":False}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("input","receipt","output","report"):
        parser.add_argument("--"+name,type=Path,required=True)
    parser.add_argument("--condition",choices=KINDS,required=True)
    a=parser.parse_args()
    report=perturb(a.input,a.output,a.condition,json.loads(a.receipt.read_text()))
    a.report.write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    print(json.dumps(report,indent=2))


if __name__=="__main__":
    main()
