"""Build research-only features from a verified clean telemetry noninterference artifact."""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import numpy as np

from scripts.audit_openvins_telemetry import parse, sha, validate_development_identity
from shield_vio.experiments.openvins_adapter import _parse_states
from shield_vio.health.openvins_telemetry import MAX_AGE_NS, MIN_LAG_NS, NAMES, align, frame_rows


def build(root, output, *, sequence="MH_01_easy", split="train"):
    validate_development_identity(sequence, split)
    report = json.loads((root / "audit/telemetry_audit.json").read_text())
    partial = report["schema_version"] == "SHIELD_VIO_OPENVINS_SERIAL_TELEMETRY_AUDIT_V2"
    if (not partial and report["schema_version"] != "SHIELD_VIO_OPENVINS_SERIAL_TELEMETRY_AUDIT_V1"
            or (partial and report.get("partial_camera_policy") != "absent observation is missing, never a zero count")
            or report["sequence"] != sequence or report["split"] != split
            or not report["baseline_export_exact_match"] or report["confirmatory"]
            or report["training_authorized"] or report["test_partition_loaded"]
            or report["canonical_features_changed"]):
        raise ValueError("noninterference gate or source provenance failed")
    raw = root / "instrumented/clean/raw"
    for name in ("state_estimate.txt", "state_deviation.txt"):
        expected = report["state_export_hashes"][name]
        if (sha(raw / name) != expected["instrumented_sha256"]
                or sha(root / "baseline/clean/raw" / name) != expected["baseline_sha256"]
                or expected["instrumented_sha256"] != expected["baseline_sha256"]):
            raise ValueError("state export hash mismatch")
    log = root / "instrumented/replay.log"
    if sha(log) != report["instrumented_log_sha256"]:
        raise ValueError("telemetry log hash mismatch")
    with log.open() as stream:
        tracks, updates = parse(stream, allow_partial_camera=partial)
    times = {t for t, _ in tracks}
    stereo = sum(all((t, c) in tracks for c in (0, 1)) for t in times)
    if partial and (len(times) != report["source_frame_timestamps"] or
                    {str(c): sum((t, c) not in tracks for t in times) for c in (0, 1)} != report["camera_missing_counts"]):
        raise ValueError("partial camera counts mismatch")
    if (stereo != report["stereo_timestamps"] or len(updates) != report["msckf_calls"]
            or sum(len(u["nis"]) for u in updates.values()) != report["nis_samples"]
            or sum(u["update"] is not None for u in updates.values()) != report["executed_updates"]):
        raise ValueError("audit counts mismatch")
    grid = np.array([s.timestamp_camera_ns for s in _parse_states(
        raw / "state_estimate.txt", raw / "state_deviation.txt")], dtype=np.int64)
    ts, x, ok = frame_rows(tracks, updates, allow_partial_camera=partial)
    full = align(grid, ts, x, ok)
    # Rebuild several prefixes without any later source frame.
    for n in sorted({max(1, len(grid) // i) for i in (2, 3, 5)}):
        keep = ts <= grid[n - 1]
        if not keep.any():
            raise ValueError("no telemetry on audited prefix")
        prefix = align(grid[:n], ts[keep], x[keep], ok[keep])
        for a, b in ((full.values, prefix.values), (full.valid, prefix.valid),
                     (full.source_timestamps_ns, prefix.source_timestamps_ns)):
            if not np.array_equal(a[:n], b):
                raise ValueError("noncausal prefix mismatch")
    if not np.all(full.valid.any(axis=0)):
        raise ValueError("one or more registered signals never observed")
    output.mkdir(parents=True, exist_ok=False)
    path = output / "openvins_telemetry_features.csv"
    with path.open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["timestamp_ns", *[n + suffix for n in NAMES
                                          for suffix in ("", "__missing", "__source_timestamp_ns")]])
        for t, row, valid, source in zip(grid, full.values, full.valid,
                                         full.source_timestamps_ns, strict=True):
            writer.writerow([int(t), *[v for a, b, c in zip(row, valid, source, strict=True)
                                      for v in (float(a), int(not b), int(c))]])
    result = {
        "schema_version": ("SHIELD_VIO_OPENVINS_TELEMETRY_SIDECAR_V2" if partial
                           else "SHIELD_VIO_OPENVINS_TELEMETRY_SIDECAR_V1"),
        "source_audit_sha256": sha(root / "audit/telemetry_audit.json"),
        "source_log_sha256": sha(log), "feature_csv_sha256": sha(path),
        "grid": "instrumented_state_camera_clock", "sequence": sequence, "split": split,
        "rows": len(grid), "source_frames": len(ts), "min_lag_ns": MIN_LAG_NS,
        "max_age_ns": MAX_AGE_NS, "prefix_invariance": True,
        "coverage": {n: float(full.valid[:, i].mean()) for i, n in enumerate(NAMES)},
        "confirmatory": False, "training_authorized": False, "test_partition_loaded": False,
        "canonical_features_changed": False,
        "claim_boundary": "Event-clock feasibility only. Wall-clock availability and multi-sequence support unverified. No labels or predictors loaded.",
    }
    (output / "sidecar_manifest.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    print(json.dumps(result, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--sequence", default="MH_01_easy")
    parser.add_argument("--split", default="train")
    args = parser.parse_args()
    build(args.root, args.output, sequence=args.sequence, split=args.split)


if __name__ == "__main__":
    main()
