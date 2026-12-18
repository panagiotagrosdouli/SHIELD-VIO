"""Write the intended exploratory run configuration before starting the simulator."""

import argparse
import hashlib
import json
from pathlib import Path

from shield_vio.ros2.simulation_profiles import goal_route, validate_options


def manifest(output, condition, mode, frontend, fault_profile, obstacle, seed, smoke, interactive):
    validate_options("indoor", condition, fault_profile, obstacle, smoke, interactive)
    if mode not in ("baseline", "shield") or frontend not in ("stereo", "openvins"):
        raise ValueError("invalid mode or frontend")
    report = {
        "schema": "SHIELD_INDOOR_EXPLORATORY_V1",
        "scene": "indoor",
        "condition": condition,
        "mode": mode,
        "frontend": frontend,
        "fault_profile": fault_profile,
        "obstacle": obstacle,
        "appearance_seed": seed,
        "world_sha256": hashlib.sha256((output / "world.sdf").read_bytes()).hexdigest(),
        "estimated_start_relative_goals": [] if interactive else goal_route("indoor", smoke),
        "smoke": smoke,
        "interactive": interactive,
        "confirmatory": False,
        "calibrated_predictor": False,
        "truth_evaluation_only": True,
    }
    (output / "run_manifest.json").write_text(json.dumps(report, indent=2) + "\n")
    return report


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, required=True)
    for name in ("condition", "mode", "frontend", "fault-profile", "obstacle"):
        p.add_argument("--" + name, required=True)
    p.add_argument("--seed", type=int, required=True)
    p.add_argument("--smoke", choices=("true", "false"), required=True)
    p.add_argument("--interactive", choices=("true", "false"), required=True)
    a = p.parse_args()
    manifest(a.output, a.condition, a.mode, a.frontend, a.fault_profile, a.obstacle,
             a.seed, a.smoke == "true", a.interactive == "true")
