"""Read verified Gazebo model-pose evidence for visualization only."""
from __future__ import annotations

import csv
import hashlib
import json
import math
from pathlib import Path


def load_reference(capture: Path):
    manifest = json.loads((capture / "capture_manifest.json").read_text())
    if (manifest["schema"] != "SHIELD_VIO_GAZEBO_MOVING_STEREO_IMU_V1"
            or manifest["hardware"] or not manifest["ground_truth_evaluation_only"]
            or manifest["reference_source"] != "Gazebo model pose, not wheel odometry"):
        raise ValueError("unexpected source provenance")
    name = "evaluation_only/model_pose.csv"
    path = capture / name
    if hashlib.sha256(path.read_bytes()).hexdigest() != manifest["sha256"][name]:
        raise ValueError("reference hash mismatch")
    with path.open() as stream:
        rows = list(csv.DictReader(stream))
    poses = []
    previous = -1
    for row in rows:
        t = int(row["timestamp_ns"])
        values = tuple(float(row[k]) for k in ("px", "py", "pz", "qw", "qx", "qy", "qz"))
        if (t <= previous or not all(math.isfinite(x) for x in values)
                or abs(math.sqrt(sum(x*x for x in values[3:])) - 1) > 1e-3):
            raise ValueError("invalid reference sample")
        poses.append((t, values))
        previous = t
    stamps = manifest["exact_pair_timestamps_ns"]
    if len(poses) < 2 or poses[0][0] > stamps[0] or poses[-1][0] < stamps[-1]:
        raise ValueError("incomplete reference support")
    if max(b[0]-a[0] for a, b in zip(poses, poses[1:])) > 100_000_000:
        raise ValueError("excessive reference gap")
    # Keep the actual pose samples inside the camera interval, no interpolation.
    selected = [(t, x) for t, x in poses if stamps[0] <= t <= stamps[-1]]
    if len(selected) < 2:
        raise ValueError("empty camera interval")
    distance = sum(math.dist(a[1][:3], b[1][:3]) for a, b in zip(selected, selected[1:]))
    if not math.isclose(distance, manifest["reference_path_length_m"], abs_tol=1e-8):
        raise ValueError("reference length differs from acquisition receipt")
    return selected, distance


def path_message(poses):
    from geometry_msgs.msg import PoseStamped
    from nav_msgs.msg import Path as PathMsg

    result = PathMsg()
    result.header.frame_id = "gazebo_world"
    for t, x in poses:
        p = PoseStamped()
        p.header.frame_id = result.header.frame_id
        p.header.stamp.sec, p.header.stamp.nanosec = divmod(t, 1_000_000_000)
        p.pose.position.x, p.pose.position.y, p.pose.position.z = x[:3]
        p.pose.orientation.w, p.pose.orientation.x, p.pose.orientation.y, p.pose.orientation.z = x[3:]
        result.poses.append(p)
    result.header.stamp = result.poses[-1].header.stamp
    return result
