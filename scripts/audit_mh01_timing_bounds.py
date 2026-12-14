"""Read-only, train-only timing feasibility diagnostic for two archived clean repeats."""
from __future__ import annotations

import argparse
import json
import tempfile
from pathlib import Path
from zipfile import ZipFile

from scripts.audit_mh01_clean_timing import SPLITS, assess, episodes
from scripts.audit_stereo_diversity_timing import HORIZONS
from scripts.gate_mh01_extension import MAX_MEMBER_BYTES, REQUIRED, digest
from shield_vio.datasets.splits import load_paper_split
from shield_vio.experiments.split_safe_development import load_canonical_prediction_run

ARCHIVE_SHA = "cec30393f0cda389daa6369b8a19d179b1866dc5305c4901807ee29e80321c4b"
ARTIFACT_ID = 16695867220
REPEATS = ("repeat1", "repeat2")
NS = 1_000_000_000


def offset_bounds(timestamps, eligible, origin, sensor_last, start, duration, horizon, tail=5.0):
    """Inclusive integer-ns offsets satisfying the original timing inequalities."""
    t = [int(x) for x in timestamps]
    mask = list(eligible)
    if not t or len(t) != len(mask) or any(b <= a for a, b in zip(t, t[1:])):
        raise ValueError("invalid timestamp axis")
    valid = [x for x, flag in zip(t, mask) if flag]
    if not valid:
        raise ValueError("no eligible clean windows")
    onset = int(origin) + round(start * NS)
    end = int(origin) + round((start + duration) * NS)
    margin = round(tail * NS)
    lower = max(t[0] + 1, valid[0] + round(horizon * NS) + 1) - onset
    upper = min(valid[-1], t[-1] - margin, int(sensor_last) - margin) - end
    return lower, upper


def intersection(bounds):
    if not bounds:
        raise ValueError("empty bounds")
    lower = max(x[0] for x in bounds)
    upper = min(x[1] for x in bounds)
    return {
        "lower_offset_ns": lower,
        "upper_offset_ns": upper,
        "feasible": lower <= upper,
        "original_offset_feasible": lower <= 0 <= upper,
    }


def extract_archive(path, root):
    if digest(path) != ARCHIVE_SHA:
        raise ValueError("unexpected repeatability artifact digest")
    with ZipFile(path) as archive:
        names = archive.namelist()
        for repeat in REPEATS:
            for member in REQUIRED:
                name = f"{repeat}/{member}"
                if names.count(name) != 1:
                    raise ValueError(f"missing or duplicate member: {name}")
                info = archive.getinfo(name)
                if info.file_size > MAX_MEMBER_BYTES:
                    raise ValueError("oversized member")
                target = root / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(archive.read(info))


def review(root):
    split = load_paper_split(SPLITS)
    all_bounds = []
    rows = []
    for repeat in REPEATS:
        base = root / repeat
        original = assess(base)
        archived = json.loads((base / "mh01_timing.json").read_text())
        if archived != original:
            raise ValueError("archived timing audit differs from recomputation")
        receipt = json.loads((base / "mh01_stereo_source_preflight.json").read_text())
        bag = receipt["sensor_only_bag"]
        runs = {
            h: load_canonical_prediction_run(
                base / "clean/canonical_v3", paper_split=split, requested_split="train",
                horizon_seconds=h, expected_dataset="euroc",
                expected_sequence="MH_01_easy", expected_estimator="openvins",
            ) for h in HORIZONS
        }
        for episode in episodes():
            for h, run in runs.items():
                bounds = offset_bounds(
                    run.timestamps_ns, run.eligible_mask, bag["first_imu_ns"],
                    bag["last_imu_ns"], episode["start_s"], episode["duration_s"], h,
                )
                all_bounds.append(bounds)
                rows.append({
                    "repeat": repeat, "episode_id": episode["id"], "horizon_s": h,
                    **intersection([bounds]),
                })
    return {
        "schema_version": "SHIELD_VIO_MH01_TIMING_BOUNDS_V1",
        "sequence": "MH_01_easy", "split": "train", "artifact_id": ARTIFACT_ID,
        "zip_sha256": ARCHIVE_SHA, "checks": rows,
        "common_offset": intersection(all_bounds),
        "confirmatory": False, "training_authorized": False,
        "test_partition_loaded": False, "degraded_replay_authorized": False,
        "corpus_extended": False, "schedule_selected": False,
        "claim_boundary": "Clean-only timing support; no schedule change or replay approval.",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--zip", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        extract_archive(args.zip, root)
        report = review(root)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report["common_offset"], indent=2))


if __name__ == "__main__":
    main()
