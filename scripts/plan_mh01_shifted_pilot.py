"""Plan one separately registered MH01 train-only pilot from pinned clean evidence."""
from __future__ import annotations

import argparse
import json
import tempfile
from pathlib import Path

from scripts.audit_mh01_clean_timing import SPLITS, assess, episodes
from scripts.audit_mh01_timing_bounds import (
    ARCHIVE_SHA, ARTIFACT_ID, NS, extract_archive, offset_bounds, review,
)
from scripts.audit_stereo_diversity_timing import HORIZONS
from scripts.resolve_stereo_episode import resolve, verify
from shield_vio.datasets.splits import load_paper_split
from shield_vio.experiments.split_safe_development import load_canonical_prediction_run

OFFSET_S = 10
PILOT_ID = "bias_drift_medium"


def shifted_episode(episode):
    return {
        **episode,
        "start_s": episode["start_s"] + OFFSET_S,
        "end_s": episode["end_s"] + OFFSET_S,
    }


def selection(report):
    bounds = report["common_offset"]
    if (
        len(report["checks"]) != 80
        or report["zip_sha256"] != ARCHIVE_SHA
        or report["artifact_id"] != ARTIFACT_ID
        or report["schedule_selected"] is not False
        or report["test_partition_loaded"] is not False
        or not bounds["feasible"]
        or not bounds["lower_offset_ns"] + 5 * NS <= OFFSET_S * NS
        or not OFFSET_S * NS <= bounds["upper_offset_ns"] - 5 * NS
    ):
        raise ValueError("fixed +10 s candidate lacks archived timing margin")
    original = resolve("MH_02_easy", PILOT_ID)
    episode = shifted_episode(original["episode"])
    condition = (
        f'{episode["kind"]}_severity_{float(episode["severity"])}'
        f'_start_{float(episode["start_s"])}_duration_{float(episode["duration_s"])}'
    )
    return {
        **original, "sequence": "MH_01_easy", "split": "train",
        "episode": episode, "condition": condition, "timing_audit_run": 49238001709,
        "timing_offset_s": OFFSET_S, "clean_archive_sha256": ARCHIVE_SHA,
        "scope": "MH01_SHIFTED_EXPLORATORY_SINGLE_PILOT_V1",
        "training_authorized": False, "confirmatory": False,
        "test_partition_loaded": False, "corpus_extended": False,
    }


def fresh_gate(root, selected):
    original = assess(root)
    if original["split"] != "train":
        raise ValueError("expected training sequence")
    canonical = root / "clean/canonical_v3"
    manifest = json.loads((canonical / "manifest.json").read_text())
    if manifest["failure_events"] != 0:
        raise ValueError("fresh clean reference contains failure events")
    receipt = json.loads((root / "mh01_stereo_source_preflight.json").read_text())
    bag = receipt["sensor_only_bag"]
    split = load_paper_split(SPLITS)
    rows = []
    for h in HORIZONS:
        run = load_canonical_prediction_run(
            canonical, paper_split=split, requested_split="train",
            horizon_seconds=h, expected_dataset="euroc",
            expected_sequence="MH_01_easy", expected_estimator="openvins",
        )
        for episode in episodes():
            lower, upper = offset_bounds(
                run.timestamps_ns, run.eligible_mask, bag["first_imu_ns"],
                bag["last_imu_ns"], episode["start_s"], episode["duration_s"], h,
            )
            passed = lower + 5 * NS <= OFFSET_S * NS <= upper - 5 * NS
            rows.append({"episode_id": episode["id"], "horizon": h, "passed": passed})
    if selected["episode"] != shifted_episode(resolve("MH_02_easy", PILOT_ID)["episode"]):
        raise ValueError("unexpected pilot identity")
    return {"checks": rows, "passed": len(rows) == 40 and all(r["passed"] for r in rows),
            "confirmatory": False, "training_authorized": False, "test_partition_loaded": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--zip", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--fresh-root", type=Path)
    parser.add_argument("--verify-root", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        extract_archive(args.zip, root)
        selected = selection(review(root))
    result = selected
    if args.fresh_root is not None:
        result = fresh_gate(args.fresh_root, selected)
    if args.verify_root is not None:
        if args.fresh_root is not None:
            raise ValueError("choose a single gate")
        result = verify(selected, args.verify_root)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))
    if args.fresh_root is not None and not result["passed"]:
        raise SystemExit("fresh clean timing gate blocked")


if __name__ == "__main__":
    main()
