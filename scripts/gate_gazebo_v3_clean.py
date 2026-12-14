"""Frozen exploratory V3 clean gate before matched post-capture fault replays."""
from __future__ import annotations

import argparse
import csv
import json
import math
from pathlib import Path

MAX_RMSE_M = 0.25
MIN_COVERAGE_S = 10.0
MIN_PRE_FAULT_ROWS = 20
FAULT_START_NS = 7_050_000_000
FAULT_END_NS = 11_050_000_000


def assess(metrics, timestamps):
    if (metrics.get("schema") != "SHIELD_VIO_GAZEBO_OPENVINS_EVAL_V1"
            or metrics.get("training_authorized") is not False
            or metrics.get("hardware") is not False):
        raise ValueError("unexpected clean metrics provenance")
    if len(timestamps) < 2 or any(b <= a for a, b in zip(timestamps, timestamps[1:])):
        raise ValueError("invalid state timestamps")
    rmse = float(metrics["ate_rmse_m"])
    coverage = (timestamps[-1] - timestamps[0]) * 1e-9
    if (not math.isfinite(rmse) or rmse < 0
            or not math.isclose(coverage, float(metrics["coverage_s"]), abs_tol=1e-7)
            or len(timestamps) != metrics["evaluated_rows"]):
        raise ValueError("invalid or inconsistent metrics")
    before = sum(t < FAULT_START_NS for t in timestamps)
    during = sum(FAULT_START_NS <= t < FAULT_END_NS for t in timestamps)
    after = sum(t >= FAULT_END_NS for t in timestamps)
    checks = {"rmse_within_bound": rmse <= MAX_RMSE_M,
              "coverage_within_bound": coverage >= MIN_COVERAGE_S,
              "pre_fault_support": before >= MIN_PRE_FAULT_ROWS,
              "fault_and_post_support": during > 0 and after > 0}
    return {"schema": "SHIELD_VIO_GAZEBO_V3_CLEAN_GATE_V1",
            "limits": {"max_rmse_m": MAX_RMSE_M, "min_coverage_s": MIN_COVERAGE_S,
                       "min_pre_fault_rows": MIN_PRE_FAULT_ROWS},
            "rmse_m": rmse, "coverage_s": coverage,
            "pre_fault_rows": before, "fault_rows": during, "post_fault_rows": after,
            "checks": checks, "passed": all(checks.values()),
            "training_authorized": False, "confirmatory": False, "hardware": False,
            "claim_boundary": "Post-development engineering screening, not certified accuracy."}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("metrics", "trajectory", "output"):
        p.add_argument("--"+name, type=Path, required=True)
    a = p.parse_args()
    with a.trajectory.open() as stream:
        timestamps = [int(row["timestamp_ns"]) for row in csv.DictReader(stream)]
    report = assess(json.loads(a.metrics.read_text()), timestamps)
    a.output.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    print(json.dumps(report, indent=2))
    if not report["passed"]:
        raise ValueError("clean V3 gate failed; fault replays blocked")


if __name__ == "__main__":
    main()
