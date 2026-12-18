"""Audit actual indoor mission artifacts; never synthesize missing observations."""

from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
from pathlib import Path

import numpy as np

from scripts.evaluate_live_mission import evaluate, nearest, poses, rows


def read_json(path: Path):
    return json.loads(path.read_text())


def independent_displacement(root: Path, mission):
    t, p, _ = poses(rows(root / "evaluation_only/truth.csv"), truth=True)
    i = nearest(t, mission["start_ns"])
    j = nearest(t, mission["end_ns"])
    return None if i is None or j is None else float(np.linalg.norm(p[j] - p[i]))


def verify_faults(root, manifest, mission, report):
    expected = set()
    if manifest["condition"] == "fault":
        if manifest["fault_profile"] in ("combined", "camera"):
            expected.add("camera_blackout")
        if manifest["fault_profile"] in ("combined", "imu"):
            expected.add("gyro_bias")
    start, end = mission["start_ns"], mission["end_ns"]
    data = [r for r in rows(root / "faults.csv") if start <= int(r["stamp_ns"]) <= end]
    counts = {name: sum(r["applied_fault"] == name for r in data) for name in expected}
    actual = {r["applied_fault"] for r in data} - {"none"}
    streams = {r["stream"] for r in data}
    checks = actual == expected and streams >= {"left", "right", "imu"}
    evidence = report.get("fault_evidence", {})
    for name, stream_names, duration, key in (
        ("camera_blackout", ("left", "right"), 5.0, "camera_blackout_verified"),
        ("gyro_bias", ("imu",), 10.0, "gyro_bias_verified"),
    ):
        if name not in expected:
            continue
        checks = checks and evidence.get(key, False)
        for stream in stream_names:
            timestamps = [int(r["stamp_ns"]) for r in data
                          if r["stream"] == stream and r["applied_fault"] == name]
            # Require delivery spanning most of the intended source-time interval,
            # not just one message. Existing verifier also checks values and timing.
            checks = checks and len(timestamps) >= 2 and (
                (max(timestamps) - min(timestamps)) / 1e9 >= 0.8 * duration
                if timestamps else False
            )
    return {"verified": bool(checks), "expected": sorted(expected),
            "observed": sorted(actual), "counts": counts}


def audit(root: Path, exit_code: int | None):
    result = {"exit_code": exit_code, "confirmatory": False, "engineering_pass": False}
    try:
        manifest = read_json(root / "run_manifest.json")
        result["manifest"] = manifest
        if manifest["schema"] != "SHIELD_INDOOR_EXPLORATORY_V1" or manifest["interactive"]:
            raise ValueError("only completed headless indoor runs are eligible")
        if hashlib.sha256((root / "world.sdf").read_bytes()).hexdigest() != manifest["world_sha256"]:
            raise ValueError("world hash differs from run manifest")
        if (root / "frontend.txt").read_text().strip() != manifest["frontend"]:
            raise ValueError("frontend differs from manifest")
        if int((root / "appearance_seed.txt").read_text()) != manifest["appearance_seed"]:
            raise ValueError("appearance seed differs from manifest")
        mission = read_json(root / "mission.json")
        if mission.get("scene") != "indoor" or mission.get("smoke") != manifest["smoke"]:
            raise ValueError("mission receipt differs from manifest")
        report = evaluate(root, frontend=manifest["frontend"])
        result["metrics"] = report
        if not mission["mission_started"] or "end_ns" not in mission:
            return result
        displacement = independent_displacement(root, mission)
        result["independent_net_displacement_m"] = displacement
        result["fault_delivery"] = verify_faults(root, manifest, mission, report)
        # Parked joint still requires independently observed link-pose samples.
        dynamic = report.get("dynamic_obstacle", {})
        obstacle_verified = (dynamic.get("motion_observed", False)
                             if manifest["obstacle"] == "moving" else
                             dynamic.get("samples", 0) > 1 and dynamic.get("y_span_m") is not None
                             and dynamic["y_span_m"] < 0.10)
        result["obstacle_verified"] = bool(obstacle_verified)
        graph_ok = (report.get("mapping_observed") and report.get("graph_nodes", 0) >= 3
                    and report.get("database_audit", {}).get("database_integrity_ok")
                    and report.get("database_audit", {}).get("stored_nodes", 0) >= 3)
        complete = (mission["mission_complete"]
                    and mission["completed_goals"] == len(manifest["estimated_start_relative_goals"]))
        fused = (manifest["frontend"] == "stereo" or
                 report.get("fused_odom_evidence", {}).get("accepted", 0) > 0)
        if manifest["frontend"] == "stereo" and manifest["condition"] == "fault" and manifest["fault_profile"] != "camera":
            raise ValueError("inertial fault comparisons require OpenVINS, not stereo")
        if manifest["smoke"]:
            # The short navigation smoke is only proof of observed movement and mapping.
            passed = (exit_code == 0 and complete and graph_ok and fused
                      and displacement is not None and displacement >= 0.5)
        else:
            passed = (exit_code == 0 and complete and graph_ok and fused
                      and result["fault_delivery"]["verified"] and obstacle_verified
                      and report.get("observability") == "observed"
                      and report.get("mission_sim_seconds", 0) > 0
                      and report.get("supported_seconds", 0)
                      >= 0.9 * report.get("mission_sim_seconds", 1))
        result["engineering_pass"] = bool(passed)
    except (OSError, ValueError, KeyError, TypeError, IndexError, ArithmeticError, sqlite3.Error) as exc:
        result["error"] = str(exc)
    return result


def compare_pair(baseline, shield):
    a, b = baseline.get("manifest", {}), shield.get("manifest", {})
    fields = ("schema", "scene", "condition", "frontend", "fault_profile", "obstacle",
              "appearance_seed", "world_sha256", "estimated_start_relative_goals",
              "smoke", "interactive")
    same = bool(a and b and all(k in a and k in b and a[k] == b[k] for k in fields)
                and a.get("mode") == "baseline" and b.get("mode") == "shield"
                and not a.get("smoke") and not a.get("interactive"))
    comparable = bool(same and baseline.get("engineering_pass") and shield.get("engineering_pass"))
    ma, mb = baseline.get("metrics", {}), shield.get("metrics", {})
    return {
        "matched_configuration_and_completed_observable_runs": comparable,
        "baseline_completed_goals": ma.get("completed_goals"),
        "shield_completed_goals": mb.get("completed_goals"),
        "unsafe_command_exposure_difference_s": (
            mb["observed_unsafe_motion_seconds"] - ma["observed_unsafe_motion_seconds"]
            if comparable else None
        ),
        "claim_boundary": "Exploratory command-exposure proxy, not collision or calibrated risk.",
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run", type=Path, required=True)
    p.add_argument("--exit-code", type=int, required=True, help="actual runner exit code")
    args = p.parse_args()
    res = audit(args.run, args.exit_code)
    (args.run / "indoor_audit.json").write_text(json.dumps(res, indent=2, allow_nan=False) + "\n")
    print(json.dumps(res, indent=2, allow_nan=False))
    raise SystemExit(0 if res["engineering_pass"] else 1)
