#!/usr/bin/env python3
"""Offline development diagnostic for stereo-only relative pose edges."""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation, Slerp


def evaluate(edges: Path, groundtruth: Path, max_gap_s: float = 0.02) -> dict:
    if not np.isfinite(max_gap_s) or max_gap_s <= 0:
        raise ValueError("max_gap_s must be finite and positive")
    with groundtruth.open(encoding="utf-8") as stream:
        rows = [r for r in csv.reader(stream) if r and not r[0].lstrip().startswith("#")]
    if len(rows) < 2:
        raise ValueError("Ground truth requires at least two rows")
    origin = int(rows[0][0])
    times = np.array([(int(r[0]) - origin) * 1e-9 for r in rows])
    poses = np.array([[float(x) for x in r[1:8]] for r in rows])
    if len(times) < 2 or np.any(np.diff(times) <= 0) or not np.all(np.isfinite(poses)):
        raise ValueError("Invalid ground truth")
    rotations = Slerp(times, Rotation.from_quat(poses[:, [4, 5, 6, 3]]))

    def pose(timestamp: int) -> np.ndarray | None:
        t = (timestamp - origin) * 1e-9
        if t < times[0] or t > times[-1]:
            return None
        j = int(np.searchsorted(times, t))
        if j < len(times) and times[j] == t:
            pass
        elif j == 0 or max(t - times[j - 1], times[j] - t) > max_gap_s:
            return None
        transform = np.eye(4)
        transform[:3, :3] = rotations([t]).as_matrix()[0]
        transform[:3, 3] = [np.interp(t, times, poses[:, k]) for k in range(3)]
        return transform

    total = missing = unmatched = 0
    translation, rotation = [], []
    rotation_residuals = []
    segments = []
    chain = np.eye(4)
    segment_start = last_end = None
    segment_edges = 0
    with edges.open(encoding="utf-8") as stream:
        for row in csv.DictReader(stream):
            total += 1
            if row["status"] != "accepted":
                missing += 1
                last_end = None
                continue
            a = pose(int(row["previous_timestamp_ns"]))
            b = pose(int(row["current_timestamp_ns"]))
            if a is None or b is None:
                unmatched += 1
                last_end = None
                continue
            estimated = np.array([float(row[f"t{i}{j}"]) for i in range(4) for j in range(4)]).reshape(4, 4)
            if not np.all(np.isfinite(estimated)):
                raise ValueError("Nonfinite accepted edge")
            start = int(row["previous_timestamp_ns"])
            end = int(row["current_timestamp_ns"])
            if end <= start:
                raise ValueError("Edge timestamps must increase")
            if last_end != start:
                chain = np.eye(4)
                segment_start = a
                segment_edges = 0
                segments.append({})
            chain = chain @ estimated
            segment_edges += 1
            last_end = end
            accumulated_reference = np.linalg.solve(segment_start, b)
            segments[-1] = {
                "edges": segment_edges,
                "end_timestamp_ns": end,
                "endpoint_translation_error_m": float(np.linalg.norm(chain[:3, 3] - accumulated_reference[:3, 3])),
                "endpoint_rotation_error_deg": float(np.degrees(Rotation.from_matrix(accumulated_reference[:3, :3].T @ chain[:3, :3]).magnitude())),
            }
            reference = np.linalg.solve(a, b)
            translation.append(float(np.linalg.norm(estimated[:3, 3] - reference[:3, 3])))
            residual_rotation = Rotation.from_matrix(reference[:3, :3].T @ estimated[:3, :3])
            rotation.append(float(np.degrees(residual_rotation.magnitude())))
            rotation_residuals.append(np.degrees(residual_rotation.as_rotvec()))
    def rmse(values: list[float]) -> float | None:
        return float(np.sqrt(np.mean(np.square(values)))) if values else None

    return {
        "confirmatory": False, "total_edges": total, "missing_edges": missing,
        "unmatched_accepted_edges": unmatched, "evaluated_edges": len(translation),
        "evaluated_fraction": len(translation) / total if total else None,
        "rotation_residual_frame": "reference current body tangent",
        "rotation_residual_mean_deg_xyz": np.mean(rotation_residuals, axis=0).tolist() if rotation_residuals else None,
        "rotation_residual_rmse_deg_xyz": np.sqrt(np.mean(np.square(rotation_residuals), axis=0)).tolist() if rotation_residuals else None,
        "contiguous_segment_count": len(segments),
        "contiguous_segments": segments,
        "translation_rmse_m": rmse(translation), "rotation_rmse_deg": rmse(rotation),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--edges", type=Path, required=True)
    parser.add_argument("--groundtruth", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = evaluate(args.edges, args.groundtruth)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
