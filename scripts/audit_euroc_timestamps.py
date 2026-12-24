"""Describe recorded timestamp alignment without estimating physical clock delay."""
import argparse
import csv
import json
from pathlib import Path

import numpy as np


def timestamps(path: Path) -> np.ndarray:
    with path.open() as stream:
        values = np.array([int(row[0]) for row in csv.reader(stream)
                           if row and not row[0].startswith("#")], dtype=np.int64)
    if len(values) < 2 or np.any(np.diff(values) <= 0):
        raise ValueError(f"Expected strictly increasing timestamps: {path}")
    return values


def summarize(offsets: np.ndarray) -> dict:
    ms = offsets.astype(float) / 1e6
    return {"count": len(ms), "mean_ms": float(np.mean(ms)),
            "median_ms": float(np.median(ms)),
            "max_abs_ms": float(np.max(np.abs(ms))),
            "p95_abs_ms": float(np.percentile(np.abs(ms), 95)),
            "future_fraction": float(np.mean(ms > 0))}


def audit(root: Path) -> dict:
    left, right, imu = (timestamps(root / "mav0" / sensor / "data.csv")
                        for sensor in ("cam0", "cam1", "imu0"))
    idx = np.searchsorted(right, left)
    before = right[np.clip(idx - 1, 0, len(right) - 1)]
    after = right[np.clip(idx, 0, len(right) - 1)]
    nearest = np.where(np.abs(before - left) <= np.abs(after - left), before, after)
    past_idx = np.searchsorted(imu, left, side="right") - 1
    valid = past_idx >= 0
    if not np.any(valid):
        raise ValueError("No causal IMU associations")
    return {"confirmatory": False, "camera_frames": len(left),
            "stereo_nearest_offset": summarize(nearest - left),
            "stereo_outside_10ms": int(np.count_nonzero(np.abs(nearest - left) > 10_000_000)),
            "imu_latest_offset": summarize(imu[past_idx[valid]] - left[valid]),
            "camera_without_prior_imu": int(np.count_nonzero(~valid)),
            "imu_period": summarize(np.diff(imu)),
            "camera_period": summarize(np.diff(left))}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sequence", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.write_text(json.dumps(audit(args.sequence), indent=2) + "\n")
