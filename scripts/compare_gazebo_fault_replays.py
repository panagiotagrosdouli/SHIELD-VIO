"""Descriptive comparison of matched OpenVINS replays on exact shared support."""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import numpy as np

from shield_vio.experiments.openvins_adapter import _rows

CONDITIONS = ("blackout", "imu_bias_drift")


def prefix(raw, cutoff_ns):
    est = _rows(raw / "state_estimate.txt")
    dev = _rows(raw / "state_deviation.txt")
    if len(est) != len(dev):
        raise ValueError("state/deviation support mismatch")
    result = {}
    last = -1
    for a, b in zip(est, dev, strict=True):
        if len(a) < 18 or len(b) < 16 or abs(a[0] - b[0]) > 5e-6:
            raise ValueError("invalid state/deviation row")
        t = round((a[0] - a[17]) * 1e9)
        if t <= last:
            raise ValueError("non-increasing state timestamps")
        last = t
        if t < cutoff_ns:
            result[t] = (a, b)
    return result


def read_trace(path):
    with path.open() as stream:
        rows = list(csv.DictReader(stream))
    data = {}
    last = -1
    for row in rows:
        t = int(row["timestamp_ns"])
        e = float(row["error_m"])
        ref = tuple(float(row[k]) for k in ("ref_x", "ref_y", "ref_z"))
        if t <= last or e < 0 or not np.isfinite([e, *ref]).all():
            raise ValueError("invalid evaluated trace")
        data[t] = (e, ref)
        last = t
    if not data:
        raise ValueError("empty evaluated trace")
    return data


def compare(clean, fault, start, end):
    common = sorted(clean.keys() & fault.keys())
    if not common:
        raise ValueError("no exact shared evaluated timestamps")
    report = {}
    for name, select in (("pre", lambda t: t < start),
                         ("fault", lambda t: start <= t < end),
                         ("post", lambda t: t >= end)):
        times = [t for t in common if select(t)]
        c = [clean[t][0] for t in times]
        f = [fault[t][0] for t in times]
        if any(clean[t][1] != fault[t][1] for t in times):
            raise ValueError("different ground truth at identical timestamp")
        report[name] = {
            "clean_rows": sum(select(t) for t in clean),
            "fault_rows": sum(select(t) for t in fault),
            "common_rows": len(times),
            "clean_rmse_m": float(np.sqrt(np.mean(np.square(c)))) if c else None,
            "fault_rmse_m": float(np.sqrt(np.mean(np.square(f)))) if f else None,
            "mean_paired_error_delta_m": float(np.mean(np.array(f)-c)) if c else None,
        }
    return report


def run(root, manifest, output):
    m = json.loads(manifest.read_text())
    if m["schema"] != "SHIELD_VIO_GAZEBO_FAULT_INPUTS_V1" or m["training_authorized"] or m["ground_truth_in_bag"]:
        raise ValueError("source manifest mismatch")
    start = m["source_first_camera_ns"] + m["fault_start_relative_ns"]
    end = m["source_first_camera_ns"] + m["fault_end_relative_ns"]
    statuses = {c: (root / c / "status.txt").read_text().strip() for c in ("clean", *CONDITIONS)}
    result = {"schema": "SHIELD_VIO_GAZEBO_MATCHED_REPLAY_V1", "statuses": statuses,
              "fault_start_ns": start, "fault_end_ns": end, "pairs": {},
              "confirmatory": False, "training_authorized": False, "hardware": False,
              "independent_physical_trajectories": 1, "predictor_evaluated": False}
    errors = []
    if statuses["clean"] != "evaluated":
        errors.append("clean baseline unavailable")
    else:
        clean = read_trace(root / "clean/evaluation/trajectory.csv")
        initial = prefix(root / "clean/raw", start)
        if len(initial) < 20:
            errors.append("insufficient clean pre-fault states")
        for condition in CONDITIONS:
            pair = result["pairs"][condition] = {"status": statuses[condition]}
            try:
                pre = prefix(root / condition / "raw", start)
                pair["pre_fault_state_rows"] = len(pre)
                pair["pre_fault_state_and_deviation_exact"] = len(initial) >= 20 and initial == pre
                if not pair["pre_fault_state_and_deviation_exact"]:
                    raise ValueError("pre-fault estimator exports differ")
                if statuses[condition] != "evaluated":
                    raise ValueError("degraded evaluation unavailable")
                fault = read_trace(root / condition / "evaluation/trajectory.csv")
                pair["epochs"] = compare(clean, fault, start, end)
                if any(pair["epochs"][k]["common_rows"] == 0 for k in ("pre", "fault", "post")):
                    raise ValueError("one or more epochs lack common support")
            except (ValueError, FileNotFoundError) as exc:
                pair["blocker"] = str(exc)
                errors.append(f"{condition}: {exc}")
    result["blockers"] = errors
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    print(json.dumps(result, indent=2))
    if errors:
        raise ValueError("matched replay not fully evaluable; see report")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "manifest", "output"):
        p.add_argument("--" + name, type=Path, required=True)
    a = p.parse_args()
    run(a.root, a.manifest, a.output)
