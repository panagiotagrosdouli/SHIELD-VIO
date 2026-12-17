"""Audit opt-in serial OpenVINS telemetry; do not change the canonical health schema."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
from decimal import Decimal
from pathlib import Path


def timestamp_ns(value):
    t = Decimal(value)
    if not t.is_finite() or t < 0:
        raise ValueError("invalid camera timestamp")
    return int(round(t * 1_000_000_000))


def nonnegative_int(value):
    n = int(value)
    if n < 0:
        raise ValueError("negative count")
    return n


def parse(lines, *, allow_partial_camera=False):
    tracks, updates = {}, {}
    last_track, last_update = {}, None
    for line in lines:
        if not line.startswith("SHIELD_"):
            continue
        tag, time, *fields = line.strip().split(",")
        t = timestamp_ns(time)
        if tag == "SHIELD_TRACK":
            camera, count = map(nonnegative_int, fields)
            if camera not in (0, 1) or t <= last_track.get(camera, -1):
                raise ValueError("unexpected camera or non-increasing track timestamp")
            last_track[camera] = t
            tracks[t, camera] = count
        elif tag == "SHIELD_MSCKF_BEGIN":
            if last_update is not None and t <= last_update:
                raise ValueError("non-increasing MSCKF timestamp")
            last_update = t
            candidate, = map(nonnegative_int, fields)
            updates[t] = {"candidates": candidate, "nis": [], "update": None}
        elif tag == "SHIELD_NIS":
            if last_update != t or updates[t]["update"] is not None:
                raise ValueError("NIS outside its MSCKF update")
            dof, nis, gate, accepted = fields
            dof, nis, gate, accepted = int(dof), float(nis), float(gate), int(accepted)
            if (dof <= 0 or not math.isfinite(nis) or nis < 0
                    or not math.isfinite(gate) or gate <= 0
                    or accepted != int(nis <= gate)):
                raise ValueError("invalid MSCKF innovation or gate")
            updates[t]["nis"].append((dof, nis, gate, accepted))
        elif tag == "SHIELD_MSCKF_UPDATE":
            if last_update != t or updates[t]["update"] is not None:
                raise ValueError("unexpected or duplicate EKF update")
            count, dimension = map(nonnegative_int, fields)
            if dimension <= 0 or count <= 0:
                raise ValueError("invalid actual update")
            updates[t]["update"] = (count, dimension)
        else:
            raise ValueError("unrecognized telemetry row")
    if not tracks or not updates or not any(u["nis"] for u in updates.values()):
        raise ValueError("missing visual or innovation telemetry")
    times = {t for t, _ in tracks}
    if {c for _, c in tracks} != {0, 1}:
        raise ValueError("one camera never observed")
    if not allow_partial_camera and any((t, c) not in tracks for t in times for c in (0, 1)):
        raise ValueError("incomplete stereo tracking telemetry")
    for t, u in updates.items():
        if t not in times or len(u["nis"]) > u["candidates"]:
            raise ValueError("inconsistent tracking/update support")
        accepted = sum(row[3] for row in u["nis"])
        if u["update"] is not None and accepted != u["update"][0]:
            raise ValueError("accepted feature count differs from actual update")
    return tracks, updates


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def validate_development_identity(sequence, split):
    if (sequence, split) not in {("MH_01_easy","train"), ("room1","development_smoke_only")}:
        raise ValueError("unregistered telemetry development source")


def audit(root, output, *, allow_partial_camera=False, sequence="MH_01_easy", split="train"):
    validate_development_identity(sequence, split)
    baseline, instrumented = (root / name / "clean/raw" for name in ("baseline", "instrumented"))
    equality = {name: {"baseline_sha256": sha(baseline / name),
                       "instrumented_sha256": sha(instrumented / name)}
                for name in ("state_estimate.txt", "state_deviation.txt")}
    exact = all(v["baseline_sha256"] == v["instrumented_sha256"] for v in equality.values())
    log = root / "instrumented/replay.log"
    with log.open() as stream:
        tracks, updates = parse(stream, allow_partial_camera=allow_partial_camera)
    output.mkdir(parents=True, exist_ok=True)
    with (output / "track_counts.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["camera_timestamp_ns", "camera_id", "active_track_observations"])
        writer.writerows((t, c, n) for (t, c), n in sorted(tracks.items()))
    with (output / "msckf_innovations.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["camera_timestamp_ns", "candidate_index", "dof", "nis", "gate", "accepted"])
        writer.writerows((t, i, *row) for t, u in updates.items() for i, row in enumerate(u["nis"]))
    with (output / "msckf_updates.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["camera_timestamp_ns", "candidates", "gated", "accepted",
                         "ekf_update_executed", "compressed_dimension"])
        for t, u in updates.items():
            writer.writerow([t, u["candidates"], len(u["nis"]), sum(r[3] for r in u["nis"]),
                             int(u["update"] is not None), u["update"][1] if u["update"] else ""])
    report = {
        "schema_version": ("SHIELD_VIO_OPENVINS_SERIAL_TELEMETRY_AUDIT_V2" if allow_partial_camera
                           else "SHIELD_VIO_OPENVINS_SERIAL_TELEMETRY_AUDIT_V1"),
        "sequence": sequence, "split": split, "baseline_export_exact_match": exact,
        "state_export_hashes": equality, "instrumented_log_sha256": sha(log),
        "stereo_timestamps": sum(all((t, c) in tracks for c in (0, 1)) for t in {t for t, _ in tracks}), "msckf_calls": len(updates),
        "nis_samples": sum(len(u["nis"]) for u in updates.values()),
        "executed_updates": sum(u["update"] is not None for u in updates.values()),
        "confirmatory": False, "training_authorized": False, "test_partition_loaded": False,
        "canonical_features_changed": False,
        "claim_boundary": "Per-feature MSCKF pre-gate NIS, not joint or SLAM NIS. Track counts per camera, not unique stereo landmarks.",
    }
    if allow_partial_camera:
        times = {t for t, _ in tracks}
        report.update({"source_frame_timestamps": len(times),
                       "camera_missing_counts": {str(c): sum((t, c) not in tracks for t in times)
                                                 for c in (0, 1)},
                       "partial_camera_policy": "absent observation is missing, never a zero count"})
    (output / "telemetry_audit.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))
    if not exact:
        raise ValueError("instrumentation changed state exports; review before integration")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--allow-partial-camera", action="store_true")
    parser.add_argument("--sequence", default="MH_01_easy")
    parser.add_argument("--split", default="train")
    args = parser.parse_args()
    audit(args.root, args.output, allow_partial_camera=args.allow_partial_camera,
          sequence=args.sequence, split=args.split)


if __name__ == "__main__":
    main()
