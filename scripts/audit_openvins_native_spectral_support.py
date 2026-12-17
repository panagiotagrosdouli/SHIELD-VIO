"""Audit joint causal support of native and spectral health on archived MH_01 clean data."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path

import numpy as np

from scripts.audit_openvins_telemetry import audit, sha
from scripts.build_openvins_telemetry_sidecar import build
from shield_vio.experiments.openvins_adapter import _parse_states
from shield_vio.health.openvins_telemetry import MAX_AGE_NS, MIN_LAG_NS, NAMES
from shield_vio.health.spectral import trailing_velocity_spectrum

SPECTRAL_NAMES = ("spectral.velocity_ac_power_m2_s2", "spectral.velocity_entropy")
SOURCE_ZIP_SHA = "52fce4fcc7c1b2ab3329a5b675266d05eb3aee70f77e984f1213a0f3437345c4"


def causal_spectral(grid, state_times, velocities):
    """Use a completed window ending at least 1 ms before the target timestamp."""
    t = np.asarray(state_times, dtype=np.int64)
    g = np.asarray(grid, dtype=np.int64)
    if g.ndim != 1 or len(g) < 1 or np.any(np.diff(g) <= 0):
        raise ValueError("invalid target grid")
    x, valid = trailing_velocity_spectrum(t, velocities, np.ones(len(t), dtype=bool))
    j = np.searchsorted(t, g - MIN_LAG_NS, side="right") - 1
    safe = np.maximum(j, 0)
    ok = (j >= 0) & (g - t[safe] <= MAX_AGE_NS) & valid[safe]
    return np.where(ok[:, None], x[safe], 0.), ok, np.where(ok, t[safe], -1)


def native_matrix(path, grid):
    with path.open(newline="") as stream:
        reader = csv.DictReader(stream)
        expected = ["timestamp_ns", *[n + suffix for n in NAMES
                       for suffix in ("", "__missing", "__source_timestamp_ns")]]
        if reader.fieldnames != expected:
            raise ValueError("unexpected native sidecar schema")
        rows = list(reader)
    if [int(r["timestamp_ns"]) for r in rows] != grid.tolist():
        raise ValueError("state and native sidecar grids differ")
    x = np.asarray([[float(r[n]) for n in NAMES] for r in rows])
    missing = np.asarray([[int(r[n + "__missing"]) for n in NAMES] for r in rows])
    src = np.asarray([[int(r[n + "__source_timestamp_ns"]) for n in NAMES] for r in rows])
    if not np.isfinite(x).all() or not np.isin(missing, [0, 1]).all():
        raise ValueError("invalid native values")
    ok = missing == 0
    age = grid[:, None] - src
    if (np.any(x[~ok] != 0) or np.any(src[~ok] != -1) or
            np.any(src[ok] < 0) or np.any(age[ok] < MIN_LAG_NS) or
            np.any(age[ok] > MAX_AGE_NS)):
        raise ValueError("invalid native source provenance")
    return x, ok, src


def support(valid):
    """Descriptive counts only; no failure labels or predictor scores."""
    n = len(valid)
    return {"rows": n, "all_observed_rows": int(valid.all(axis=1).sum()),
            "any_observed_rows": int(valid.any(axis=1).sum()),
            "all_observed_fraction": float(valid.all(axis=1).mean()),
            "per_feature_observed_rows": valid.sum(axis=0).tolist()}


def run(root, archive, output):
    if hashlib.sha256(archive.read_bytes()).hexdigest() != SOURCE_ZIP_SHA:
        raise ValueError("source ZIP hash mismatch")
    # The caller extracts the pinned source; also reverify every selected member
    # directly against the ZIP to prevent accidental source substitution.
    from zipfile import ZipFile
    members = [f"{rep}/clean/raw/{name}" for rep in ("baseline", "instrumented")
               for name in ("state_estimate.txt", "state_deviation.txt")]
    members.append("instrumented/replay.log")
    with ZipFile(archive) as z:
        for name in members:
            if z.namelist().count(name) != 1 or (root / name).read_bytes() != z.read(name):
                raise ValueError("source member differs from pinned archive")
    output.mkdir(parents=True, exist_ok=False)
    try:
        audit(root, output / "strict-audit")
    except ValueError as exc:
        if str(exc) != "incomplete stereo tracking telemetry":
            raise
    else:
        raise ValueError("original rejection not reproduced")
    audit(root, root / "audit", allow_partial_camera=True)
    build(root, output / "native")
    raw = root / "instrumented/clean/raw"
    states = _parse_states(raw / "state_estimate.txt", raw / "state_deviation.txt")
    t = np.asarray([s.timestamp_camera_ns for s in states], dtype=np.int64)
    v = np.asarray([s.velocity for s in states])
    spectral, ok, src = causal_spectral(t, t, v)
    for n in sorted({len(t)//2, len(t)//3, len(t)//5}):
        if n < 1:
            continue
        partial = causal_spectral(t[:n], t[:n], v[:n])
        for a, b in zip((spectral, ok, src), partial, strict=True):
            np.testing.assert_array_equal(a[:n], b)
    native_path = output / "native/openvins_telemetry_features.csv"
    x, native_ok, native_src = native_matrix(native_path, t)
    names = (*NAMES, *SPECTRAL_NAMES)
    valid = np.column_stack((native_ok, ok, ok))
    values = np.column_stack((x, spectral))
    source = np.column_stack((native_src, src, src))
    path = output / "joint_features.csv"
    with path.open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["timestamp_ns", *[n + suffix for n in names
                        for suffix in ("", "__missing", "__source_timestamp_ns")]])
        for stamp, row, good, sources in zip(t, values, valid, source, strict=True):
            writer.writerow([int(stamp), *[value for a, b, c in zip(row, good, sources, strict=True)
                             for value in (float(a), int(not b), int(c))]])
    report = {
        "schema_version": "SHIELD_VIO_NATIVE_SPECTRAL_SUPPORT_V1",
        "source_zip_sha256": SOURCE_ZIP_SHA, "sequence": "MH_01_easy", "split": "train",
        "condition": "clean", "features": list(names),
        "native_support": support(native_ok), "spectral_support": support(valid[:, -2:]),
        "joint_support": support(valid),
        "feature_csv_sha256": sha(path), "state_grid": "instrumented_camera_clock",
        "spectral_samples": 32, "relative_jitter": 0.05, "min_lag_ns": MIN_LAG_NS,
        "max_age_ns": MAX_AGE_NS, "prefix_invariance": True,
        "confirmatory": False, "training_authorized": False, "test_partition_loaded": False,
        "canonical_features_changed": False, "labels_loaded": False,
        "claim_boundary": "One clean development sequence; event-clock support only. No deployment latency, failure discrimination or generalization claim.",
    }
    (output / "support.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    print(json.dumps(report, indent=2, allow_nan=False))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "archive", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    run(args.root, args.archive, args.output)


if __name__ == "__main__":
    main()
