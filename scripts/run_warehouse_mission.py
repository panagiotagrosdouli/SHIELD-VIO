"""Run matched warehouse missions and generate an offline interactive replay."""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

from shield_vio.simulation.warehouse_mission import GOAL, RACKS, RADIUS, SCENARIOS, SEEDS, WALL, run_suite


def run(output):
    output.mkdir(parents=True, exist_ok=False)
    results = run_suite()
    summary = []
    for case in results:
        row = {k: v for k, v in case.items() if k != "rows"}
        summary.append(row)
        name = f'{case["scenario"]}_{case["seed"]}_{"shield" if case["protected"] else "baseline"}'
        with (output / (name + ".csv")).open("w", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(case["rows"][0]))
            writer.writeheader()
            writer.writerows(case["rows"])
    aggregates = {}
    for scenario in SCENARIOS:
        aggregates[scenario] = {}
        for protected in (False, True):
            cases = [c for c in summary if c["scenario"] == scenario and c["protected"] == protected]
            aggregates[scenario]["shield" if protected else "baseline"] = {
                "runs": len(cases), "completed": sum(c["completed"] for c in cases),
                "collision_bound": sum(c["collision_bound"] for c in cases),
                "mean_duration_s": sum(c["duration_s"] for c in cases) / len(cases),
                "mean_localization_rmse_m": sum(c["localization_rmse_m"] for c in cases) / len(cases),
                "mean_intervention_s": sum(c["intervention_s"] for c in cases) / len(cases),
                "minimum_clearance_bound_m": min(c["min_clearance_bound_m"] for c in cases),
            }
    report = {"schema": "SHIELD_VIO_WAREHOUSE_SIM_V1", "synthetic": True,
              "confirmatory": False, "trained_predictor": False, "held_out_loaded": False,
              "seeds": SEEDS, "aggregates": aggregates, "runs": summary,
              "claim_boundary": "Fixed altitude point-mass simulation; proxy visual measurements and independent velocity loop. Collision bound conservative; not a physical or OpenVINS validation."}
    (output / "summary.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    data = {"results": results, "racks": RACKS, "wall": WALL, "radius": RADIUS, "goal": GOAL.tolist()}
    template = Path("assets/simulation/warehouse_replay.html").read_text()
    (output / "warehouse_replay.html").write_text(template.replace("__SIMULATION_DATA__", json.dumps(data, allow_nan=False)))
    print(json.dumps({"aggregates": aggregates}, indent=2))
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    run(parser.parse_args().output)
