"""Descriptive comparison of two distinct simulated trajectories, identical VIO settings."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path

import numpy as np


def read_trace(path):
    with path.open() as stream:
        rows = list(csv.DictReader(stream))
    data = {}
    last = -1
    for row in rows:
        t = int(row["timestamp_ns"])
        e = float(row["error_m"])
        if t <= last or not np.isfinite(e) or e < 0:
            raise ValueError("invalid error trace")
        data[t] = e
        last = t
    if not data:
        raise ValueError("empty trace")
    return data


def comparison(a, b):
    common = sorted(a.keys() & b.keys())
    if not common:
        raise ValueError("no exact shared simulator timestamps")
    return {"original_rows": len(a), "candidate_rows": len(b), "common_rows": len(common),
            "common_start_ns": common[0], "common_end_ns": common[-1],
            "original_common_rmse_m": float(np.sqrt(np.mean([a[t]**2 for t in common]))),
            "candidate_common_rmse_m": float(np.sqrt(np.mean([b[t]**2 for t in common])))}


def run(original, candidate, output):
    old_hashes = json.loads((original / "input/config_hashes.json").read_text())
    new_hashes = json.loads((candidate / "input/config_hashes.json").read_text())
    for root, receipt in ((original, old_hashes), (candidate, new_hashes)):
        for name, expected in receipt.items():
            if hashlib.sha256((root / "input/config" / name).read_bytes()).hexdigest() != expected:
                raise ValueError("config hash receipt mismatch")
    if old_hashes != new_hashes:
        raise ValueError("VIO configuration changed")
    old, new = (json.loads((root / "evaluation/metrics.json").read_text())
                for root in (original, candidate))
    for report in (old, new):
        if report["schema"] != "SHIELD_VIO_GAZEBO_OPENVINS_EVAL_V1" or report["training_authorized"]:
            raise ValueError("unexpected metrics provenance")
    a, b = (read_trace(root / "evaluation/trajectory.csv") for root in (original, candidate))
    report = {"schema": "SHIELD_VIO_GAZEBO_CHASSIS_REPLAY_COMPARISON_V1",
              "configuration_identical": True, "original": old, "candidate": new,
              "shared_simulator_time": comparison(a, b),
              "same_physical_trajectory": False, "confirmatory": False,
              "training_authorized": False, "hardware": False,
              "claim_boundary": "Post-hoc simulator correction, descriptive errors on different trajectories. No causal attribution or accuracy acceptance."}
    output.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("original", "candidate", "output"):
        p.add_argument("--"+name, type=Path, required=True)
    a = p.parse_args()
    run(a.original, a.candidate, a.output)
