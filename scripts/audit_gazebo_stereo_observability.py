"""Offline sensor-only diagnostic of pinned Gazebo rendered stereo streams."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path

import cv2
import numpy as np

from scripts.prepare_gazebo_openvins_replay import nominal_rig

RATIO = 0.75
MAX_EPIPOLAR_PX = 1.5
MIN_DISPARITY_PX = 0.5
MIN_DEPTH_M = 0.05
MAX_DEPTH_M = 15.0


def geometry_mask(left, right, focal, baseline):
    left, right = np.asarray(left, dtype=float), np.asarray(right, dtype=float)
    if left.shape != right.shape or left.ndim != 2 or left.shape[1] != 2:
        raise ValueError("invalid correspondence shape")
    if not np.isfinite(left).all() or not np.isfinite(right).all() or focal <= 0 or baseline <= 0:
        raise ValueError("invalid geometry")
    disparity = left[:, 0] - right[:, 0]
    vertical = np.abs(left[:, 1] - right[:, 1])
    depth = np.divide(focal * baseline, disparity, out=np.full_like(disparity, np.inf),
                      where=disparity > 0)
    valid = ((vertical <= MAX_EPIPOLAR_PX) & (disparity >= MIN_DISPARITY_PX)
             & (depth >= MIN_DEPTH_M) & (depth <= MAX_DEPTH_M))
    return valid, vertical, depth


def ratio_matches(a, b):
    if a is None or b is None or len(a) < 2 or len(b) < 2:
        return []
    matcher = cv2.BFMatcher(cv2.NORM_HAMMING)
    forward = {p.queryIdx: p.trainIdx for pair in matcher.knnMatch(a, b, k=2)
               if len(pair) == 2 for p, q in [pair] if p.distance < RATIO*q.distance}
    reverse = {p.queryIdx: p.trainIdx for pair in matcher.knnMatch(b, a, k=2)
               if len(pair) == 2 for p, q in [pair] if p.distance < RATIO*q.distance}
    return sorted((i, j) for i, j in forward.items() if reverse.get(j) == i)


def summarize(rows, key):
    x = np.asarray([row[key] for row in rows], dtype=float)
    return {"minimum": float(x.min()), "median": float(np.median(x)),
            "p10": float(np.percentile(x, 10)), "p90": float(np.percentile(x, 90)),
            "zero_rows": int(np.count_nonzero(x == 0))}


def audit(source, destination):
    capture = source / "capture"
    m = json.loads((capture / "capture_manifest.json").read_text())
    if (m["schema"] != "SHIELD_VIO_GAZEBO_MOVING_STEREO_IMU_V1" or m["hardware"]
            or m["training_authorized"] or not m["rendered_images"]):
        raise ValueError("unexpected capture provenance")
    stamps = m["exact_pair_timestamps_ns"]
    if len(stamps) != 360 or np.any(np.diff(stamps) != 50_000_000):
        raise ValueError("unexpected stereo time support")
    info_file = capture / "camera_info.json"
    if hashlib.sha256(info_file.read_bytes()).hexdigest() != m["sha256"]["camera_info.json"]:
        raise ValueError("camera info hash mismatch")
    rig = nominal_rig(source / "generated/sensor_lab.sdf", json.loads(info_file.read_text()))
    if not np.allclose(rig["left"]["intrinsics"], rig["right"]["intrinsics"]):
        raise ValueError("rectified equal-intrinsics diagnostic not applicable")
    focal = rig["left"]["intrinsics"][0]
    cv2.setNumThreads(1)
    cv2.setRNGSeed(17)
    orb = cv2.ORB_create(nfeatures=500, fastThreshold=10)
    rows = []
    previous = None
    for t in stamps:
        images = []
        for side in ("left", "right"):
            name = f"{side}/{t}.png"
            raw = (capture / name).read_bytes()
            if hashlib.sha256(raw).hexdigest() != m["sha256"][name]:
                raise ValueError("image hash mismatch")
            image = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_GRAYSCALE)
            if image is None or image.shape != (240, 320):
                raise ValueError("invalid image")
            images.append(image)
        (lk, ld), (rk, rd) = [orb.detectAndCompute(im, None) for im in images]
        matches = ratio_matches(ld, rd)
        l = np.asarray([lk[i].pt for i, _ in matches], dtype=float).reshape(-1, 2)
        r = np.asarray([rk[j].pt for _, j in matches], dtype=float).reshape(-1, 2)
        valid, vertical, depth = geometry_mask(l, r, focal, 0.12)
        temporal = None if previous is None else len(ratio_matches(previous, ld))
        previous = ld
        rows.append({"timestamp_ns": t, "left_keypoints": len(lk), "right_keypoints": len(rk),
                     "mutual_ratio_matches": len(matches), "geometry_matches": int(valid.sum()),
                     "median_vertical_residual_px": float(np.median(vertical)) if len(vertical) else None,
                     "median_valid_depth_m": float(np.median(depth[valid])) if valid.any() else None,
                     "left_temporal_matches": temporal, "left_contrast_std": float(images[0].std()),
                     "right_contrast_std": float(images[1].std())})
    destination.mkdir(parents=True, exist_ok=False)
    with (destination / "frame_diagnostics.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    report = {"frames": len(rows), "opencv_version": cv2.__version__,
              "source_manifest_sha256": hashlib.sha256((capture / "capture_manifest.json").read_bytes()).hexdigest(),
              "stereo_geometry_matches": summarize(rows, "geometry_matches"),
              "mutual_ratio_matches": summarize(rows, "mutual_ratio_matches"),
              "left_keypoints": summarize(rows, "left_keypoints"),
              "right_keypoints": summarize(rows, "right_keypoints"),
              "left_temporal_matches": summarize([row for row in rows if row["left_temporal_matches"] is not None],
                                                 "left_temporal_matches"),
              "first_temporal_row_missing": True}
    return report


def run(original, candidate, output):
    output.mkdir(parents=True, exist_ok=False)
    report = {"schema": "SHIELD_VIO_GAZEBO_STEREO_OBSERVABILITY_V1",
              "original": audit(original, output / "original"),
              "supported_chassis": audit(candidate, output / "supported_chassis"),
              "method": {"orb_features": 500, "fast_threshold": 10, "mutual_ratio": RATIO,
                         "max_vertical_residual_px": MAX_EPIPOLAR_PX,
                         "min_disparity_px": MIN_DISPARITY_PX, "depth_range_m": [MIN_DEPTH_M, MAX_DEPTH_M]},
              "hardware": False, "confirmatory": False, "training_authorized": False,
              "uses_ground_truth": False, "openvins_internal_tracking": False,
              "claim_boundary": "Descriptor-match availability and nominal epipolar consistency only; not independent calibration, tracking survival, depth accuracy or causal attribution."}
    (output / "summary.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("original", "candidate", "output"):
        p.add_argument("--"+name, type=Path, required=True)
    a = p.parse_args()
    run(a.original, a.candidate, a.output)
