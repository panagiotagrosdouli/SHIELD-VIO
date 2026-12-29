"""Two-room sensor-only independent stereo PnP versus raw gyro feasibility."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path

import cv2
import numpy as np
import yaml

from scripts.audit_tumvi_room1 import pinned_openvins_calibration
from scripts.perturb_tumvi_gyro_bag import verify_identity
from scripts.perturb_tumvi_visual_bag import update_hash
from scripts.convert_euroc_rosbag import _stamp_ns
from scripts.build_euroc_stereo_ros1_bag import sha
from shield_vio.vision.stereo_pnp import StereoPnPFrontend
from shield_vio.health.rotation_consistency import gyro_camera_rotation, rotation_disagreement_rad_s

STRIDE=5
MIN_INLIERS=20
MAX_RMSE_PX=2.
MIN_RATIO=.5
# Fixed virtual pinhole focal length, same orientation as original cameras.
K=np.array([[250.,0.,255.5],[0.,250.,255.5],[0.,0.,1.]])


def frontend(calibration):
    pinned_openvins_calibration(calibration)
    raw=(calibration/"kalibr_imucam_chain.yaml").read_text()
    d=yaml.safe_load(raw.split("\n",1)[1])
    maps=[]
    transforms=[]
    for name in ("cam0","cam1"):
        c=d[name]
        fx,fy,cx,cy=c["intrinsics"]
        original=np.array([[fx,0,cx],[0,fy,cy],[0,0,1.]])
        maps.append(cv2.fisheye.initUndistortRectifyMap(original,np.array(c["distortion_coeffs"]),
                        np.eye(3),K,(512,512),cv2.CV_32FC1))
        transforms.append(np.asarray(c["T_cam_imu"],float))
    relative=transforms[1]@np.linalg.inv(transforms[0])
    f=StereoPnPFrontend(K,K,relative[:3,:3],relative[:3,3],max_features=1000,
                        min_pnp_correspondences=MIN_INLIERS)
    return f,maps,transforms[0][:3,:3]


def visual_rows(path,calibration,receipt):
    from rosbags.rosbag1 import Reader
    from rosbags.typesys import Stores,get_typestore
    f,maps,r_ci=frontend(calibration)
    store=get_typestore(Stores.ROS1_NOETIC)
    prev=None
    last=None
    images={}
    count=0
    digests=[hashlib.sha256(),hashlib.sha256()]
    result=[]
    with Reader(path) as reader:
        connections=[c for c in reader.connections if c.topic in ("/cam0/image_raw","/cam1/image_raw")]
        if len(connections)!=2:
            raise ValueError("invalid camera connections")
        for c,t,raw in reader.messages(connections=connections):
            camera=int(c.topic[4])
            m=store.deserialize_ros1(raw,c.msgtype)
            if _stamp_ns(m.header)!=t or m.encoding!="mono8" or (m.height,m.width,m.step)!=(512,512,512):
                raise ValueError("invalid camera frame")
            pix=np.asarray(m.data).reshape(512,512)
            digests[camera].update(pix.tobytes())
            if camera in images or (images and t!=next(iter(images.values()))[0]):
                raise ValueError("unpaired stereo")
            images[camera]=(t,pix.copy())
            if len(images)<2:
                continue
            if count%STRIDE==0:
                left,right=[cv2.remap(images[i][1],*maps[i],cv2.INTER_LINEAR) for i in (0,1)]
                if prev is not None:
                    motion=f.estimate_motion(prev,left)
                    valid=(motion is not None and motion.inlier_count>=MIN_INLIERS
                           and motion.inlier_count/motion.correspondence_count>=MIN_RATIO
                           and motion.reprojection_rmse_px<=MAX_RMSE_PX
                           and 200_000_000<=t-last<=300_000_000)
                    result.append((last,t,motion if valid else None))
                prev=f.build_landmarks(left,right)
                last=t
            count+=1
            images.clear()
    if images or count!=receipt["camera_pairs"] or [d.hexdigest() for d in digests]!=receipt["camera_pixel_sha256"]:
        raise ValueError("camera stream identity mismatch")
    return result,r_ci


def imu_rows(path,expected_count,expected_digest=None):
    from rosbags.rosbag1 import Reader
    from rosbags.typesys import Stores,get_typestore
    store=get_typestore(Stores.ROS1_NOETIC)
    t=[];w=[];digest=hashlib.sha256()
    with Reader(path) as reader:
        con=[c for c in reader.connections if c.topic=="/imu0"]
        if len(con)!=1:
            raise ValueError("invalid IMU connection")
        for c,ns,raw in reader.messages(connections=con):
            m=store.deserialize_ros1(raw,c.msgtype)
            if _stamp_ns(m.header)!=ns:
                raise ValueError("IMU clock mismatch")
            t.append(ns);w.append([m.angular_velocity.x,m.angular_velocity.y,m.angular_velocity.z])
            update_hash(digest,ns,raw)
    if len(t)!=expected_count or (expected_digest is not None and digest.hexdigest()!=expected_digest):
        raise ValueError("IMU payload identity mismatch")
    return np.array(t,dtype=np.int64),np.array(w),digest.hexdigest()


def evaluate(visual,r_ci,t,w):
    rows=[]
    for start,end,motion in visual:
        g=gyro_camera_rotation(t,w,start,end,r_ci)
        score=None if motion is None or g is None else rotation_disagreement_rad_s(
            motion.rotation_current_previous,g,(end-start)*1e-9)
        rows.append({"start_ns":start,"end_ns":end,"visual_valid":int(motion is not None),
                     "imu_valid":int(g is not None),"residual_rad_s":score,
                     "pnp_inliers":None if motion is None else motion.inlier_count,
                     "pnp_rmse_px":None if motion is None else motion.reprojection_rmse_px})
    return rows


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ("nominal","low","high","receipts","calibration","output"):
        p.add_argument("--"+n,type=Path,required=True)
    a=p.parse_args()
    cv2.setNumThreads(1)
    cv2.setRNGSeed(1729)
    receipt=json.loads((a.receipts/"bag_receipt.json").read_text())
    sequence,_,_,ni,_=verify_identity(a.nominal,receipt)
    visual,r_ci=visual_rows(a.nominal,a.calibration,receipt)
    a.output.mkdir(parents=True,exist_ok=False)
    arms={}
    for name,path in (("nominal",a.nominal),("gyro_step_low",a.low),("gyro_step_high",a.high)):
        expected=None
        if name!="nominal":
            f=json.loads((a.receipts/(name+".json")).read_text())
            if (f["sequence"]!=sequence or f["condition"]!=name or f["source_bag_sha256"]!=receipt["bag_sha256"]
                or f["output_bag_sha256"]!=sha(path) or not f["camera_payloads_unchanged"]
                or not f["output_readback_verified"] or f["ground_truth_in_bag"] or f["test_partition_loaded"]):
                raise ValueError("fault receipt mismatch")
            expected=f["output_imu_sha256"]
        t,w,digest=imu_rows(path,ni,expected)
        rows=evaluate(visual,r_ci,t,w)
        with (a.output/(name+".csv")).open("w",newline="") as stream:
            writer=csv.DictWriter(stream,fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
        valid=np.array([r["residual_rad_s"] for r in rows if r["residual_rad_s"] is not None])
        arms[name]={"intervals":len(rows),"valid":len(valid),
                    "median_residual_rad_s":float(np.median(valid)) if len(valid) else None,
                    "p95_residual_rad_s":float(np.quantile(valid,.95)) if len(valid) else None,
                    "imu_payload_sha256":digest}
    report={"sequence":sequence,"arms":arms,"stride_frames":STRIDE,
            "min_pnp_inliers":MIN_INLIERS,"max_pnp_rmse_px":MAX_RMSE_PX,
            "min_pnp_inlier_fraction":MIN_RATIO,"camera_clock_offset_assumed_s":0.,
            "raw_gyro_bias_correction":False,"visual_reused_only_because_camera_bytes_identical":True,
            "confirmatory":False,"training_authorized":False,"test_partition_loaded":False,
            "claim_boundary":"Sensor-only residual feasibility; no alarm threshold, no reference or injection schedule input, no event or safety claim. Missing pairs not zero."}
    (a.output/"summary.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    print(json.dumps(report,indent=2,allow_nan=False))


if __name__=="__main__":
    main()
