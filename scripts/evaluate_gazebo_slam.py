"""Evaluate live simulated SLAM against independent Gazebo model poses (offline only)."""
import argparse
import csv
import json
from pathlib import Path

import numpy as np

from scripts.evaluate_ros2_slam import compare, read_positions


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", required=True, type=Path)
    parser.add_argument("--evidence", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    manifest = json.loads((args.capture / "capture_manifest.json").read_text())
    stamps = manifest["exact_pair_timestamps_ns"]
    with (args.capture / "evaluation_only/model_pose.csv").open() as stream:
        truth = {int(r["timestamp_ns"]): np.array([float(r[k]) for k in ("px", "py", "pz")])
                 for r in csv.DictReader(stream)}
    odom, _ = read_positions(args.evidence / "odom.csv")
    graph, missing = read_positions(args.evidence / "optimized_graph.csv")
    report = compare(odom, graph, truth, stamps, max_gap_ns=100_000_000,
                     delta_tolerance_ns=150_000_000)
    report.update({"graph_rows_missing_timestamp": missing, "simulated": True,
                   "reference_source": "independent Gazebo model pose",
                   "ground_truth_evaluation_only": True, "live_openvins": False})
    args.output.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
