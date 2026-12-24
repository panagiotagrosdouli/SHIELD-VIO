"""Offline comparison of visual edges with uncorrected body gyro integration."""
import argparse
import csv
import json
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation


def audit(edges: Path, imu: Path) -> dict:
    with imu.open() as stream:
        rows = [row for row in csv.reader(stream) if row and not row[0].startswith("#")]
    times = np.array([int(row[0]) for row in rows], dtype=np.int64)
    gyro = np.array([[float(x) for x in row[1:4]] for row in rows])
    if len(times) < 2 or np.any(np.diff(times) <= 0) or not np.all(np.isfinite(gyro)):
        raise ValueError("Invalid IMU samples")
    residuals = []
    midpoint_residuals = []
    skipped = 0
    with edges.open() as stream:
        for row in csv.DictReader(stream):
            if row["status"] != "accepted":
                continue
            start, end = int(row["previous_timestamp_ns"]), int(row["current_timestamp_ns"])
            a, b = np.searchsorted(times, [start, end])
            if (a >= b or b >= len(times) or times[a] != start or times[b] != end
                    or np.any(np.diff(times[a:b + 1]) > 10_000_000)):
                skipped += 1
                continue
            integrated = Rotation.identity()
            midpoint = Rotation.identity()
            for k in range(a, b):
                dt = (times[k + 1] - times[k]) * 1e-9
                integrated = integrated * Rotation.from_rotvec(gyro[k] * dt)
                midpoint = midpoint * Rotation.from_rotvec(0.5 * (gyro[k] + gyro[k + 1]) * dt)
            matrix = np.array([float(row[f"t{i}{j}"]) for i in range(3) for j in range(3)]).reshape(3, 3)
            visual = Rotation.from_matrix(matrix)
            residuals.append(np.degrees((integrated.inv() * visual).as_rotvec()))
            midpoint_residuals.append(np.degrees((midpoint.inv() * visual).as_rotvec()))
    if not residuals:
        raise ValueError("No matched accepted edges")
    values = np.asarray(residuals)
    mid = np.asarray(midpoint_residuals)
    return {"confirmatory": False, "matched_edges": len(values),
            "skipped_accepted_edges": skipped, "gyro_bias_corrected": False,
            "mean_residual_deg_xyz": values.mean(axis=0).tolist(),
            "rmse_deg_xyz": np.sqrt(np.mean(values ** 2, axis=0)).tolist(),
            "midpoint_mean_residual_deg_xyz": mid.mean(axis=0).tolist(),
            "midpoint_rmse_deg_xyz": np.sqrt(np.mean(mid ** 2, axis=0)).tolist(),
            "midpoint_rotation_rmse_deg": float(np.sqrt(np.mean(np.sum(mid ** 2, axis=1)))),
            "rotation_rmse_deg": float(np.sqrt(np.mean(np.sum(values ** 2, axis=1))))}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--edges", type=Path, required=True)
    parser.add_argument("--imu", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.write_text(json.dumps(audit(args.edges, args.imu), indent=2) + "\n")
