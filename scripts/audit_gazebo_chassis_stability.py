"""Evaluation-only physics audit of original and supported Gazebo capture."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path

import numpy as np

MAX_TILT_DEG = 3.0
MAX_ACCEL_NORM = 30.0


def statistics(q, a):
    q, a = np.asarray(q, dtype=float), np.asarray(a, dtype=float)
    if (q.ndim != 2 or q.shape[1] != 4 or len(q) < 2 or a.ndim != 2
            or a.shape[1] != 3 or len(a) < 2 or not np.isfinite(q).all()
            or not np.isfinite(a).all() or np.max(abs(np.linalg.norm(q, axis=1)-1)) > 1e-3):
        raise ValueError("invalid pose or IMU")
    q = q / np.linalg.norm(q, axis=1, keepdims=True)
    # Angle between the body up direction and world up (independent of yaw).
    tilt = np.degrees(np.arccos(np.clip(1-2*(q[:, 1]**2+q[:, 2]**2), -1, 1)))
    accel = np.linalg.norm(a, axis=1)
    return {"pose_rows": len(q), "imu_rows": len(a), "max_tilt_deg": float(tilt.max()),
            "max_acceleration_norm_mps2": float(accel.max()),
            "median_acceleration_norm_mps2": float(np.median(accel)),
            "tilt_above_limit_rows": int(np.count_nonzero(tilt > MAX_TILT_DEG)),
            "acceleration_above_limit_rows": int(np.count_nonzero(accel > MAX_ACCEL_NORM)),
            "passed": bool(tilt.max() <= MAX_TILT_DEG and accel.max() <= MAX_ACCEL_NORM)}


def read_capture(root):
    manifest = json.loads((root / "capture_manifest.json").read_text())
    if (manifest["schema"] != "SHIELD_VIO_GAZEBO_MOVING_STEREO_IMU_V1"
            or manifest["hardware"] or not manifest["ground_truth_evaluation_only"]
            or manifest["training_authorized"]):
        raise ValueError("invalid provenance")
    data = {}
    for name in ("evaluation_only/model_pose.csv", "imu.csv"):
        p = root / name
        if hashlib.sha256(p.read_bytes()).hexdigest() != manifest["sha256"][name]:
            raise ValueError("capture digest mismatch")
        with p.open() as stream:
            data[name] = list(csv.DictReader(stream))
    pose, imu = data["evaluation_only/model_pose.csv"], data["imu.csv"]
    first, last = manifest["exact_pair_timestamps_ns"][0], manifest["exact_pair_timestamps_ns"][-1]
    for rows in (pose, imu):
        stamps = [int(x["timestamp_ns"]) for x in rows]
        if len(stamps) < 2 or any(b <= a for a, b in zip(stamps, stamps[1:])):
            raise ValueError("invalid time support")
        if stamps[0] > first or stamps[-1] < last:
            raise ValueError("incomplete camera interval")
    q = [[float(x[k]) for k in ("qw","qx","qy","qz")] for x in pose if first <= int(x["timestamp_ns"]) <= last]
    a = [[float(x[k]) for k in ("ax","ay","az")] for x in imu if first <= int(x["timestamp_ns"]) <= last]
    report = statistics(q, a)
    report["camera_pairs"] = manifest["camera_pairs"]
    report["reference_path_length_m"] = manifest["reference_path_length_m"]
    report["capture_manifest_sha256"] = hashlib.sha256((root / "capture_manifest.json").read_bytes()).hexdigest()
    return report


def run(original, candidate, output):
    old = read_capture(original)
    new = read_capture(candidate)
    report = {"schema": "SHIELD_VIO_GAZEBO_CHASSIS_STABILITY_V1",
              "original": old, "supported_chassis": new,
              "limits": {"max_tilt_deg": MAX_TILT_DEG, "max_acceleration_norm_mps2": MAX_ACCEL_NORM},
              "original_rejection_reproduced": not old["passed"],
              "candidate_physics_gate_passed": new["passed"],
              "confirmatory": False, "training_authorized": False, "estimator_run": False,
              "claim_boundary": "Post-hoc physical model correction; not proof of cause or VIO accuracy."}
    output.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    print(json.dumps(report, indent=2))
    if old["passed"] or not new["passed"]:
        raise ValueError("chassis gate failed; retain both outcomes")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("original", "candidate", "output"):
        p.add_argument("--"+name, type=Path, required=True)
    a = p.parse_args()
    run(a.original, a.candidate, a.output)
