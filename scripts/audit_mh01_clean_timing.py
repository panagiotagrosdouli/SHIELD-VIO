"""Audit existing shared degradation timings on the missing train sequence only."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from scripts.audit_stereo_diversity_timing import HORIZONS, timing_counts
from scripts.plan_stereo_diversity import plan
from scripts.preflight_mh01_stereo_source import source_plan
from shield_vio.datasets.splits import load_paper_split
from shield_vio.experiments.split_safe_development import load_canonical_prediction_run

DESIGN = Path("configs/paper/stereo_diversity_plan.yaml")
FAILURE = Path("configs/paper/failure_primary_v3.yaml")
SPLITS = Path("configs/paper/public_dataset_splits.yaml")
SEQUENCE = "MH_01_easy"
PLAN_BLOB = "cb2741ee6066735545da1208ad8e75502d9bcf9c"


def episodes():
    raw = DESIGN.read_bytes()
    if hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest() != PLAN_BLOB:
        raise ValueError("original shared timing design changed")
    rows = plan(DESIGN)["runs"]
    shared = [r["episode"] for r in rows if r["sequence"] == "MH_02_easy"]
    if len(shared) != 7:
        raise ValueError("expected seven shared episodes")
    return [dict(id="legacy_noise", start_s=60.0, duration_s=20.0, end_s=80.0)] + shared


def assess(root: Path):
    source_plan()
    receipt = json.loads((root / "mh01_stereo_source_preflight.json").read_text())
    bag = receipt["sensor_only_bag"]
    if (receipt.get("sequence") != SEQUENCE or receipt.get("split") != "train"
            or receipt.get("source_preflight_pass") is not True
            or receipt.get("source_sha256") != source_plan()["source_sha256"]
            or bag.get("ground_truth_in_bag") is not False
            or any(receipt.get(k) is not False for k in (
                "confirmatory", "training_authorized", "test_partition_loaded"))):
        raise ValueError("invalid training source receipt")
    canonical = root / "clean" / "canonical_v3"
    manifest = json.loads((canonical / "manifest.json").read_text())
    if (manifest["failure_config_sha256"] != hashlib.sha256(FAILURE.read_bytes()).hexdigest()
            or manifest["degradation_condition"] != "clean" or manifest["seed"] != 0):
        raise ValueError("invalid clean reference")
    split = load_paper_split(SPLITS)
    runs = {h: load_canonical_prediction_run(
        canonical, paper_split=split, requested_split="train", horizon_seconds=h,
        expected_dataset="euroc", expected_sequence=SEQUENCE, expected_estimator="openvins")
        for h in HORIZONS}
    rows = []
    for e in episodes():
        counts = {str(h): timing_counts(
            run.timestamps_ns, run.eligible_mask, bag["first_imu_ns"],
            e["start_s"], e["duration_s"], h, 5.0) for h, run in runs.items()}
        sensor_margin = bag["last_imu_ns"] >= bag["first_imu_ns"] + round((e["end_s"] + 5) * 1e9)
        rows.append({"episode": e, "horizons": counts, "sensor_margin": sensor_margin,
                     "timing_pass": sensor_margin and all(c["timing_pass"] for c in counts.values())})
    return {"sequence": SEQUENCE, "split": "train", "episodes": rows,
            "timing_passed": sum(r["timing_pass"] for r in rows),
            "timing_blocked": sum(not r["timing_pass"] for r in rows),
            "confirmatory": False, "training_authorized": False,
            "test_partition_loaded": False, "degraded_replay_authorized": False,
            "corpus_extended": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = assess(args.root)
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))
    if result["timing_blocked"]:
        raise SystemExit("shared timing audit blocked; no degraded replay")


if __name__ == "__main__":
    main()
