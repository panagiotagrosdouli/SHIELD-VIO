"""Plan or serially execute matched indoor ROS 2 / Gazebo engineering experiments."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess

from scripts.evaluate_indoor_mission import audit, compare_pair

SCENARIOS = {
    "normal": ("clean", "combined", "parked"),
    "dynamic": ("clean", "combined", "moving"),
    "visual": ("fault", "camera", "moving"),
    "inertial": ("fault", "imu", "moving"),
    "combined": ("fault", "combined", "moving"),
}


def plan(frontend, scenarios, seeds):
    if frontend not in ("stereo", "openvins"):
        raise ValueError("invalid frontend")
    if len(set(seeds)) != len(seeds) or not seeds:
        raise ValueError("provide distinct appearance seeds")
    if len(set(scenarios)) != len(scenarios) or not scenarios:
        raise ValueError("provide distinct scenarios")
    if frontend == "stereo" and any(name in ("inertial", "combined") for name in scenarios):
        raise ValueError("IMU scenarios require OpenVINS; stereo-only does not fuse IMU")
    return [
        {"scenario": name, "seed": seed, "condition": SCENARIOS[name][0],
         "fault_profile": SCENARIOS[name][1], "obstacle": SCENARIOS[name][2],
         "frontend": frontend, "mode": mode, "arm": f"{name}_{seed}_{mode}"}
        for seed in seeds for name in scenarios for mode in ("baseline", "shield")
    ]


def execute(output, arms, openvins_ws):
    repo = Path(__file__).resolve().parents[1]
    output = output.resolve()
    # Resolve before changing child working directory. Do not overwrite any prior runs.
    if arms[0]["frontend"] == "openvins" and not (openvins_ws / "install/setup.bash").is_file():
        raise ValueError("built OpenVINS overlay required")
    output.mkdir(parents=True, exist_ok=False)
    (output / "plan.json").write_text(json.dumps(arms, indent=2) + "\n")
    results = {}
    for arm in arms:
        folder = output / arm["arm"]
        cmd = ["bash", str(repo / "scripts/run_live_vio_mission.sh"), arm["condition"], arm["mode"],
               str(folder), str(openvins_ws), "--scene=indoor",
               f"--fault-profile={arm['fault_profile']}", f"--obstacle={arm['obstacle']}"]
        if arm["frontend"] == "stereo":
            cmd.append("--stereo")
        env = os.environ.copy()
        env["SHIELD_MISSION_SEED"] = str(arm["seed"])
        # Serial fresh starts: the existing runner owns one isolated ROS domain.
        run = subprocess.run(cmd, cwd=repo, env=env, check=False)
        folder.mkdir(exist_ok=True)
        result = audit(folder, run.returncode)
        results[arm["arm"]] = result
        (folder / "indoor_audit.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
        (output / "cases.json").write_text(json.dumps(results, indent=2, allow_nan=False) + "\n")
    pairs = {}
    for arm in arms:
        if arm["mode"] == "baseline":
            prefix = f"{arm['scenario']}_{arm['seed']}"
            pairs[prefix] = compare_pair(results[prefix + "_baseline"], results[prefix + "_shield"])
    report = {"confirmatory": False, "calibrated_predictor": False, "cases": results, "pairs": pairs}
    (output / "comparison.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    return all(x["matched_configuration_and_completed_observable_runs"] for x in pairs.values())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frontend", choices=("stereo", "openvins"), default="stereo")
    parser.add_argument("--scenarios", choices=tuple(SCENARIOS), nargs="+")
    parser.add_argument("--seeds", type=int, nargs="+", default=[1729])
    parser.add_argument("--output", type=Path)
    parser.add_argument("--openvins-ws", type=Path, default=Path.home() / "shield_openvins_ws")
    parser.add_argument("--execute", action="store_true", help="otherwise print plan without running ROS")
    a = parser.parse_args()
    scenarios = a.scenarios or (("normal", "dynamic", "visual") if a.frontend == "stereo"
                                else tuple(SCENARIOS))
    arms = plan(a.frontend, scenarios, a.seeds)
    if a.execute:
        if a.output is None:
            parser.error("--execute requires a new --output directory")
        raise SystemExit(0 if execute(a.output, arms, a.openvins_ws.expanduser().resolve()) else 1)
    print(json.dumps(arms, indent=2))
