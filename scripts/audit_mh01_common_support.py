"""Score exact common camera timestamps with one ground-truth association."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile

import numpy as np

from shield_vio.evaluation.euroc import (
    TimestampedTrajectory, associate_ground_truth, load_euroc_ground_truth,
)
from shield_vio.evaluation.metrics import ate, rpe

ARCHIVE_SHA = "4516e1b5e5b38da0123f9e05f26b46c12122ffd68b4affd72fc3c3016f103d8c"
CELLS = ("original_0", "original_40", "reconstructed_0", "reconstructed_40")


def read_rows(stream):
    result = {}
    previous = None
    for row in csv.DictReader(stream):
        t = int(row["frame_timestamp_ns"])
        p = [float(row[k]) for k in ("px", "py", "pz")]
        if (previous is not None and t <= previous) or not np.isfinite(p).all():
            raise ValueError("invalid trajectory row")
        result[t] = p
        previous = t
    if len(result) < 3:
        raise ValueError("insufficient trajectory samples")
    return result


def common_positions(runs):
    common = sorted(set.intersection(*(set(r) for r in runs.values())))
    if len(common) < 3:
        raise ValueError("insufficient common camera timestamps")
    return np.asarray(common, dtype=np.int64), {
        name: np.asarray([r[t] for t in common]) for name, r in runs.items()}


def score(runs, gt):
    t, positions = common_positions(runs)
    seconds = t.astype(float) * 1e-9
    first = next(iter(positions.values()))
    times, _, truth = associate_ground_truth(
        TimestampedTrajectory(seconds, first), gt, max_gap=0.02)
    indices = np.searchsorted(seconds, times)
    if not np.array_equal(seconds[indices], times):
        raise ValueError("association changed common timestamps")
    result = {}
    for name, p in positions.items():
        p = p[indices]
        result[name] = {"ate_rmse_m": ate(p, truth, align=True, with_scale=False),
                        "rpe_translation_rmse_m": rpe(p, truth, delta=1, align=True, with_scale=False)}
    return {"common_camera_samples": len(t), "common_associated_samples": len(times),
            "first_camera_ns": int(t[0]), "last_camera_ns": int(t[-1]),
            "common_duration_s": float(times[-1] - times[0]), "metrics": result,
            "associated_samples_fraction": {k: len(times) / len(v) for k, v in runs.items()}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("archive", "sequence-root", "root", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    if hashlib.sha256(args.archive.read_bytes()).hexdigest() != ARCHIVE_SHA:
        raise ValueError("unexpected archived diagnostic ZIP")
    import io
    with ZipFile(args.archive) as z:
        runs = {name: read_rows(io.StringIO(z.read(name + "/imported/trajectory.csv").decode()))
                for name in CELLS}
    for name in ("repeat1", "repeat2"):
        with (args.root / name / "clean/imported/trajectory.csv").open() as f:
            runs[name] = read_rows(f)
    gt = load_euroc_ground_truth(args.sequence_root, relative_time=False)
    report = {"sequence": "MH_01_easy", "split": "train",
              "archived_four": score({k: runs[k] for k in CELLS}, gt),
              "all_six": score(runs, gt),
              "confirmatory": False, "training_authorized": False,
              "test_partition_loaded": False, "corpus_extended": False}
    args.output.write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
