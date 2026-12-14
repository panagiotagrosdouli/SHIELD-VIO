"""Evaluate the first OpenVINS moving Gazebo replay; no reference input to estimator."""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import numpy as np

from shield_vio.experiments.openvins_adapter import _parse_states


def rotation(q):
    w, x, y, z = np.asarray(q, dtype=float) / np.linalg.norm(q)
    return np.array([[1-2*(y*y+z*z), 2*(x*y-z*w), 2*(x*z+y*w)],
                     [2*(x*y+z*w), 1-2*(x*x+z*z), 2*(y*z-x*w)],
                     [2*(x*z-y*w), 2*(y*z+x*w), 1-2*(x*x+y*y)]])


def evaluate(source, raw, output):
    states = _parse_states(raw / "state_estimate.txt", raw / "state_deviation.txt")
    rows = list(csv.DictReader((source / "capture/evaluation_only/model_pose.csv").open()))
    t = np.array([int(r["timestamp_ns"]) for r in rows], dtype=np.int64)
    p = np.array([[float(r[k]) for k in ("px", "py", "pz")] for r in rows])
    q = np.array([[float(r[k]) for k in ("qw", "qx", "qy", "qz")] for r in rows])
    if np.any(np.diff(t) <= 0):
        raise ValueError("invalid reference ordering")
    # Model origin -> base/IMU translation from the frozen SDF. No fitted scale.
    p += np.array([rotation(v) @ np.array([0, 0, 0.12]) for v in q])
    s = np.array([row.timestamp_camera_ns for row in states], dtype=np.int64)
    keep = (s >= t[0]) & (s <= t[-1])
    if keep.sum() < 100:
        raise ValueError("fewer than 100 states on reference support")
    s = s[keep]
    if s[-1] - s[0] < 8_000_000_000:
        raise ValueError("insufficient estimator time coverage")
    est = np.array([row.position for row, k in zip(states, keep, strict=True) if k])
    ref = np.column_stack([np.interp(s, t, p[:, i]) for i in range(3)])
    # Align yaw and translation at the first state only, not over the full trajectory.
    first_state = next(row for row, k in zip(states, keep, strict=True) if k)
    ri = int(np.argmin(np.abs(t - s[0])))
    r0, r1 = rotation(first_state.orientation_wxyz), rotation(q[ri])
    delta = np.arctan2(r1[1, 0], r1[0, 0]) - np.arctan2(r0[1, 0], r0[0, 0])
    c, d = np.cos(delta), np.sin(delta)
    yaw = np.array([[c, -d, 0], [d, c, 0], [0, 0, 1]])
    aligned = (est - est[0]) @ yaw.T + ref[0]
    errors = np.linalg.norm(aligned - ref, axis=1)
    report = {"schema": "SHIELD_VIO_GAZEBO_OPENVINS_EVAL_V1", "simulated": True,
              "confirmatory": False, "hardware": False, "training_authorized": False,
              "alignment": "first state yaw and translation, no fitted scale",
              "state_rows": len(states), "evaluated_rows": len(s),
              "coverage_s": float((s[-1]-s[0])*1e-9), "first_state_s": float(s[0]*1e-9),
              "last_state_s": float(s[-1]*1e-9), "ate_rmse_m": float(np.sqrt(np.mean(errors**2))),
              "final_error_m": float(errors[-1]), "max_error_m": float(errors.max()),
              "reference_path_m": float(np.linalg.norm(np.diff(ref, axis=0), axis=1).sum()),
              "estimated_path_m": float(np.linalg.norm(np.diff(aligned, axis=0), axis=1).sum())}
    output.mkdir(parents=True, exist_ok=False)
    with (output / "trajectory.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["timestamp_ns", "est_x", "est_y", "est_z", "ref_x", "ref_y", "ref_z", "error_m"])
        writer.writerows([int(ti), *a, *b, e] for ti, a, b, e in zip(s, aligned, ref, errors, strict=True))
    (output / "metrics.json").write_text(json.dumps(report, indent=2, allow_nan=False))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "raw", "output"):
        p.add_argument("--" + name, type=Path, required=True)
    a = p.parse_args()
    evaluate(a.source, a.raw, a.output)
