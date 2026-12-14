"""Compare V2 and textured V3 sensor-only visual availability; preserve negative results."""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
import xml.etree.ElementTree as ET

from scripts.audit_gazebo_stereo_observability import audit


def longest_zero_run(rows):
    current = longest = 0
    for row in rows:
        current = current + 1 if int(row["geometry_matches"]) == 0 else 0
        longest = max(current, longest)
    return longest


def verify_scene(baseline, candidate):
    old, new = (ET.parse(p / "generated/sensor_lab.sdf").getroot().find("world")
                for p in (baseline, candidate))
    added = new.find("model[@name='textured_side_wall']")
    if added is None:
        raise ValueError("side wall missing")
    new.remove(added)
    # Ignore indentation introduced by serialization, preserve all attributes and value strings.
    def normalized(element):
        return (element.tag, element.attrib, (element.text or "").strip(),
                [normalized(c) for c in element])
    if normalized(old) != normalized(new):
        raise ValueError("unexpected world or robot change beyond side wall")


def run(baseline, candidate, output):
    verify_scene(baseline, candidate)
    output.mkdir(parents=True, exist_ok=False)
    report = {"schema": "SHIELD_VIO_GAZEBO_TEXTURE_CANDIDATE_V1",
              "baseline": audit(baseline, output / "baseline"),
              "candidate": audit(candidate, output / "candidate"),
              "engineering_limits": {"max_consecutive_zero_pairs": 5, "min_median_matches": 35},
              "scene_only_change": True, "training_authorized": False, "confirmatory": False,
              "hardware": False, "estimator_run": False, "same_physical_trajectory": False}
    for key in ("baseline", "candidate"):
        with (output / key / "frame_diagnostics.csv").open() as stream:
            report[key]["longest_consecutive_zero_pairs"] = longest_zero_run(csv.DictReader(stream))
    a, b = report["baseline"], report["candidate"]
    report["candidate_gate_passed"] = (a["longest_consecutive_zero_pairs"] > 5
        and b["longest_consecutive_zero_pairs"] <= 5
        and b["stereo_geometry_matches"]["median"] >= 35)
    (output / "summary.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    print(json.dumps(report, indent=2))
    if not report["candidate_gate_passed"]:
        raise ValueError("texture candidate does not satisfy fixed availability gate")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("baseline", "candidate", "output"):
        p.add_argument("--"+name, type=Path, required=True)
    a = p.parse_args()
    run(a.baseline, a.candidate, a.output)
