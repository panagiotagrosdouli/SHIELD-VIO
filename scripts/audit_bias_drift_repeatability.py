"""Repeatability audit of the actual bias-drift pilot and its matrix repetition."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

from scripts.audit_diversity_matrix import HORIZONS, PILOT_EPISODE, PILOT_SEQUENCE, inspect
from scripts.materialize_predictor_corpus import SPLIT
from shield_vio.datasets.splits import load_paper_split
from shield_vio.experiments.split_safe_development import load_canonical_prediction_run


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def compare_runs(left, right):
    if (left.feature_names != right.feature_names
            or (left.dataset, left.sequence, left.estimator, left.split, left.degradation_condition, left.seed)
            != (right.dataset, right.sequence, right.estimator, right.split, right.degradation_condition, right.seed)):
        raise ValueError("repeat identity or feature schema mismatch")
    same_t = np.array_equal(left.timestamps_ns, right.timestamps_ns)
    same_events = (np.array_equal(left.events.onsets_ns, right.events.onsets_ns)
                   and np.array_equal(left.events.offsets_ns, right.events.offsets_ns))
    if not same_t:
        return {"timestamps_equal": False, "events_equal": bool(same_events), "pass": False}
    diff = np.abs(left.features - right.features)
    close = np.isclose(left.features, right.features, rtol=1e-8, atol=1e-10)
    labels = int(np.count_nonzero(left.labels != right.labels))
    eligibility = int(np.count_nonzero(left.eligible_mask != right.eligible_mask))
    return {"timestamps_equal": True, "events_equal": bool(same_events),
            "samples": len(left.timestamps_ns), "features_bitwise_value_equal": bool(np.array_equal(left.features, right.features)),
            "feature_rows_outside_tolerance": int(np.count_nonzero(~close.all(axis=1))),
            "max_absolute_feature_difference": float(diff.max()),
            "label_disagreements": labels, "eligibility_disagreements": eligibility,
            "pass": bool(close.all() and same_events and not labels and not eligibility)}


def same_sensor_subsets(left, right):
    keys = ("cam0_imu_subset_sha256", "cam1_subset_sha256")
    return all(left[key] == right[key] for key in keys)


def assess(pilot, repeat):
    a = inspect(pilot, PILOT_SEQUENCE, PILOT_EPISODE, pilot=True)
    b = inspect(repeat, PILOT_SEQUENCE, PILOT_EPISODE)
    same_source = same_sensor_subsets(a["source"], b["source"])
    receipts = [json.loads((root / "degradation_receipt.json").read_text()) for root in (pilot, repeat)]
    degradation_keys = ("episode", "origin_ns", "source_imu_sha256", "output_imu_sha256", "perturbed_samples")
    same_intervention = all(receipts[0][key] == receipts[1][key] for key in degradation_keys)
    split = load_paper_split(SPLIT)
    reports = {}
    for kind in ("clean", "noise"):
        paths = [root / kind / "canonical_v3" for root in (pilot, repeat)]
        hashes = {name: {"pilot": sha(paths[0] / name), "repeat": sha(paths[1] / name)}
                  for name in ("prediction_dataset.csv", "prediction_targets.csv", "failure_events.csv")}
        results = {}
        for h in HORIZONS:
            runs = [load_canonical_prediction_run(path, paper_split=split, requested_split="train",
                        horizon_seconds=h, expected_dataset="euroc", expected_sequence=PILOT_SEQUENCE,
                        expected_estimator="openvins") for path in paths]
            results[str(h)] = compare_runs(*runs)
        reports[kind] = {"canonical_file_hashes": hashes, "horizons": results}
    passed = same_source and same_intervention and all(
        h["pass"] for r in reports.values() for h in r["horizons"].values())
    return {"same_frozen_sensor_subsets": same_source, "same_imu_intervention": same_intervention,
            "rtol": 1e-8, "atol": 1e-10, "replays": reports, "repeatability_pass": passed,
            "training_authorized": False, "confirmatory": False, "test_partition_loaded": False,
            "claim_boundary": "Same sequence and deterministic intervention repeated, not independent observations. Numerical equivalence within specified tolerances is distinct from byte identity."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pilot", type=Path, required=True)
    parser.add_argument("--repeat", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = assess(args.pilot, args.repeat)
    args.output.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))
    if not report["repeatability_pass"]:
        raise SystemExit("repeatability discrepancy requires review")


if __name__ == "__main__":
    main()
