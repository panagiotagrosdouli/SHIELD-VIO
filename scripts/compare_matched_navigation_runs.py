#!/usr/bin/env python3
"""Compare paired protected/unprotected mission summaries from executed runs.

Each input JSON must be generated from an actual ROS 2 recording and contain a
stable mission/scenario identity plus provenance hashes. The tool rejects
unmatched or incomplete missions and reports raw paired deltas; it does not
select safety weights or invent a scalar utility score.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

IDENTITY = ("mission_id", "sequence_id", "scenario_id", "seed", "trial")
METRICS = (
    "completion_time_s",
    "path_length_m",
    "collision_count",
    "near_miss_count",
    "terminal_estimator_error_m",
    "integrated_estimator_error_m_s",
    "intervention_duration_s",
    "estimator_failure_duration_s",
)
PROVENANCE = ("rosbag_sha256", "parameters_sha256", "calibration_sha256")


def load_run(path: Path, expected_mode: str) -> dict:
    run = json.loads(path.read_text(encoding="utf-8"))
    if run.get("mode") != expected_mode:
        raise ValueError(f"{path}: expected mode={expected_mode!r}")
    if run.get("mission_status") != "succeeded":
        raise ValueError(f"{path}: mission did not complete successfully")
    for key in (*IDENTITY, *METRICS, *PROVENANCE):
        if key not in run:
            raise ValueError(f"{path}: required field {key!r} is missing")
    for key in METRICS:
        value = run[key]
        if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
            raise ValueError(f"{path}: metric {key!r} must be a non-negative number")
    for key in PROVENANCE:
        value = str(run[key]).lower()
        if len(value) != 64 or any(char not in "0123456789abcdef" for char in value):
            raise ValueError(f"{path}: {key} must be a 64-character SHA-256")
    return run


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--protected", type=Path, required=True)
    parser.add_argument("--unprotected", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    protected = load_run(args.protected, "protected")
    unprotected = load_run(args.unprotected, "unprotected")
    mismatches = [key for key in IDENTITY if protected[key] != unprotected[key]]
    if mismatches:
        raise ValueError(f"runs are not paired on mission and degradation identity: {mismatches}")
    deltas = {key: protected[key] - unprotected[key] for key in METRICS}
    result = {
        "paired": True,
        "mission_identity": {key: protected[key] for key in IDENTITY},
        "both_missions_completed": True,
        "protected_minus_unprotected": deltas,
        "protective_utility_vector": {
            "collisions_avoided": -deltas["collision_count"],
            "near_misses_avoided": -deltas["near_miss_count"],
            "estimator_error_change_m": deltas["terminal_estimator_error_m"],
            "estimator_error_integral_change_m_s": deltas["integrated_estimator_error_m_s"],
            "intervention_time_change_s": deltas["intervention_duration_s"],
            "mission_time_change_s": deltas["completion_time_s"],
        },
        "provenance": {"protected": {k: protected[k] for k in PROVENANCE}, "unprotected": {k: unprotected[k] for k in PROVENANCE}},
        "interpretation": "paired descriptive deltas only; inference requires the frozen grouped analysis protocol",
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
