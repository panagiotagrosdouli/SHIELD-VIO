"""Offline matched-source-time metric evaluation of EuRoC stereo SLAM."""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import numpy as np

from shield_vio.datasets.euroc import read_camera_frames
from shield_vio.evaluation.metrics import align_positions


def read_positions(path, ground_truth=False):
    positions = {}
    missing = 0
    with path.open(newline="") as stream:
        if ground_truth:
            rows = ((r[0], r[1:4]) for r in csv.reader(stream)
                    if r and not r[0].lstrip().startswith("#"))
        else:
            rows = ((r["timestamp_ns"], [r[k] for k in ("x", "y", "z")])
                    for r in csv.DictReader(stream))
        for stamp, xyz in rows:
            if not stamp:
                missing += 1
                continue
            t = int(stamp)
            p = np.asarray(xyz, dtype=float)
            if t <= 0 or t in positions or p.shape != (3,) or not np.isfinite(p).all():
                raise ValueError(f"invalid or duplicate pose in {path}")
            positions[t] = p
    if len(positions) < 3:
        raise ValueError(f"insufficient poses in {path}")
    return positions, missing


def compare(odom, graph, truth, source_stamps, max_gap_ns=20_000_000,
            delta_ns=1_000_000_000, delta_tolerance_ns=50_000_000):
    if min(max_gap_ns, delta_ns, delta_tolerance_ns) <= 0 or delta_tolerance_ns >= delta_ns:
        raise ValueError("invalid association or RPE interval")
    gt_t = np.array(sorted(truth), dtype=np.int64)
    gt_p = np.array([truth[int(t)] for t in gt_t])
    candidates = sorted(set(odom) & set(graph) & set(source_stamps))
    selected, target = [], []
    for t in candidates:
        j = int(np.searchsorted(gt_t, t))
        if j < len(gt_t) and gt_t[j] == t:
            p = gt_p[j]
        elif 0 < j < len(gt_t) and int(gt_t[j] - gt_t[j - 1]) <= max_gap_ns:
            a = (t - int(gt_t[j - 1])) / int(gt_t[j] - gt_t[j - 1])
            p = gt_p[j - 1] * (1 - a) + gt_p[j] * a
        else:
            continue
        selected.append(t)
        target.append(p)
    if len(selected) < 3:
        raise ValueError("fewer than three shared source timestamps with ground truth")
    target = np.asarray(target)
    times = np.asarray(selected, dtype=np.int64)
    pairs = []
    for i, t in enumerate(times):
        expected = int(t) + delta_ns
        j = int(np.searchsorted(times, expected))
        valid = [k for k in (j - 1, j) if i < k < len(times)]
        if valid:
            k = min(valid, key=lambda x: abs(int(times[x]) - expected))
            if abs(int(times[k]) - expected) <= delta_tolerance_ns:
                pairs.append((i, k))

    def metrics(poses):
        aligned = align_positions(np.asarray([poses[t] for t in selected]), target)
        residual = aligned - target
        errors = [residual[j] - residual[i] for i, j in pairs]
        return {
            "ate_rmse_m": float(np.sqrt(np.mean(np.sum(residual ** 2, axis=1)))),
            "relative_displacement_rmse_m": (
                float(np.sqrt(np.mean(np.sum(np.asarray(errors) ** 2, axis=1))))
                if errors else None),
        }

    return {
        "alignment": "SE3_position_only_no_scale",
        "shared_source_samples": len(selected),
        "source_camera_samples": len(set(source_stamps)),
        "raw_odom_source_coverage": len(set(odom) & set(source_stamps)) / len(set(source_stamps)),
        "graph_source_coverage": len(set(graph) & set(source_stamps)) / len(set(source_stamps)),
        "matched_duration_s": (selected[-1] - selected[0]) / 1e9,
        "max_gt_bracket_ns": max_gap_ns,
        "relative_displacement_interval_ns": delta_ns,
        "interval_tolerance_ns": delta_tolerance_ns,
        "relative_displacement_pairs": len(pairs),
        "raw_odom": metrics(odom),
        "optimized_graph": metrics(graph),
        "confirmatory": False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sequence", required=True, type=Path)
    parser.add_argument("--evidence", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    odom, _ = read_positions(args.evidence / "odom.csv")
    graph, missing = read_positions(args.evidence / "optimized_graph.csv")
    truth, _ = read_positions(
        args.sequence / "mav0/state_groundtruth_estimate0/data.csv", ground_truth=True)
    source = [f.timestamp_ns for f in read_camera_frames(args.sequence)]
    result = compare(odom, graph, truth, source)
    result["graph_rows_missing_timestamp"] = missing
    result["sequence"] = args.sequence.name
    args.output.parent.mkdir(parents=True, exist_ok=True)
    rendered = json.dumps(result, indent=2)
    args.output.write_text(rendered + "\n")
    print(rendered)


if __name__ == "__main__":
    main()
