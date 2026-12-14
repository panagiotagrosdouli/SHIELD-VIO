"""Offline proof of a real simulator motion, not merely an available action server."""
import argparse
import csv
import json
import math
from pathlib import Path


def read_rows(path):
    with path.open() as stream:
        return list(csv.DictReader(stream))


def evaluate(mission, truth, commands, graph):
    start, end = mission.get("start_ns", 0), mission.get("end_ns", 0)
    poses = [(int(r["timestamp_ns"]), float(r["x"]), float(r["y"])) for r in truth
             if start <= int(r["timestamp_ns"]) <= end]
    displacement = math.hypot(poses[-1][1]-poses[0][1], poses[-1][2]-poses[0][2]) if len(poses)>1 else 0.
    command_rows = [r for r in commands if start <= int(r["sim_ns"]) <= end]
    moving = sum(abs(float(r["applied_v"])) > .01 for r in command_rows)
    checks = {"lifecycle_active": mission.get("last_readiness", {}).get("lifecycle_active") is True,
              "goal_completed": mission.get("mission_complete") is True and mission.get("completed_goals")==1,
              "truth_displacement_at_least_half_meter": displacement >= .5,
              "observed_applied_motion": moving > 0,
              "map_has_multiple_nodes": graph.get("graph_nodes",0)>=3 and graph.get("mapping_observed") is True}
    return {"checks": checks, "truth_displacement_m": displacement, "truth_samples": len(poses),
            "moving_command_samples": moving, "graph_nodes": graph.get("graph_nodes",0),
            "passed": all(checks.values()), "confirmatory": False,
            "note": "Stereo-only navigation smoke, not a loop-closure or VIO accuracy benchmark."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    root = parser.parse_args().root
    try:
        report = evaluate(json.loads((root/"navigation_smoke.json").read_text()),
                          read_rows(root/"session/evaluation_only/truth.csv"),
                          read_rows(root/"session/commands.csv"),
                          json.loads((root/"session/slam/summary.json").read_text()))
    except (OSError, ValueError, KeyError) as exc:
        report = {"passed": False, "error": str(exc)}
    (root/"navigation_evidence.json").write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(report,indent=2))
    if not report["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
