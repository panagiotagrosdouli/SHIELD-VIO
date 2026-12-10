#!/usr/bin/env python3
"""Development-only V3 corpus preflight; never fit a predictor or read test artifacts."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from shield_vio.datasets.splits import load_paper_split
from shield_vio.experiments.split_safe_development import (
    DEVELOPMENT_SPLITS,
    load_canonical_prediction_run,
)


def assess(root: Path, split_config: Path, failure_config: Path, *,
           dataset: str = "euroc", estimator: str = "openvins",
           horizon: float = 2.0) -> dict:
    split = load_paper_split(split_config)
    expected_hash = hashlib.sha256(failure_config.read_bytes()).hexdigest()
    reports = {}
    blockers = []
    schema = None
    for partition in DEVELOPMENT_SPLITS:
        expected = sorted(i.sequence for i in split.partition(partition) if i.dataset == dataset)
        positives, negatives, events = 0, 0, 0
        positive_sequences, negative_sequences = set(), set()
        missing, invalid, runs = [], [], []
        for sequence in expected:
            sequence_root = root / sequence
            paths = sorted(p.parent for p in sequence_root.glob("*/seed_*/canonical/canonical_manifest.json"))
            if (sequence_root / "canonical_manifest.json").is_file():
                if paths:
                    invalid.append({"sequence": sequence, "path": str(sequence_root),
                                    "reason": "mixed flat and nested layout; fitting would ignore nested runs"})
                    continue
                paths.append(sequence_root)
            if not paths:
                missing.append(sequence)
                continue
            keys = set()
            for path in paths:
                try:
                    manifest = json.loads((path / "canonical_manifest.json").read_text())
                    if manifest.get("schema_version") != "SHIELD_VIO_PUBLIC_CANONICAL_V2":
                        raise ValueError("versioned canonical artifacts required")
                    if manifest.get("failure_config_sha256") != expected_hash:
                        raise ValueError("failure definition hash mismatch")
                    run = load_canonical_prediction_run(
                        path, paper_split=split, requested_split=partition, horizon_seconds=horizon,
                        expected_dataset=dataset, expected_sequence=sequence, expected_estimator=estimator,
                    )
                    if run.evidence_level != "PUBLIC_DATASET_DEVELOPMENT":
                        raise ValueError("real development evidence required")
                    key = (run.degradation_condition, run.seed)
                    if key in keys:
                        raise ValueError("duplicate run identity")
                    if schema is not None and run.feature_names != schema:
                        raise ValueError("feature schema mismatch")
                    schema = run.feature_names
                    keys.add(key)
                    labels = run.labels[run.eligible_mask]
                    pos = int(labels.sum())
                    neg = len(labels) - pos
                    n_events = len(run.events.onsets_ns)
                    positives += pos
                    negatives += neg
                    events += n_events
                    if pos:
                        positive_sequences.add(sequence)
                    if neg:
                        negative_sequences.add(sequence)
                    runs.append({"sequence": sequence, "condition": key[0], "seed": key[1],
                                 "positive": pos, "negative": neg, "events": n_events})
                except (ValueError, KeyError, TypeError, OSError) as exc:
                    invalid.append({"sequence": sequence, "path": str(path), "reason": str(exc)})
        if not expected or missing or invalid:
            blockers.append(f"{partition}: missing or invalid registered artifacts")
        if not positives or not negatives:
            blockers.append(f"{partition}: both eligible classes required")
        if not events:
            blockers.append(f"{partition}: no labeled events")
        reports[partition] = {"expected_sequences": expected, "missing_sequences": missing,
                              "invalid_runs": invalid, "runs": runs, "positive_windows": positives,
                              "negative_windows": negatives, "failure_events": events,
                              "sequences_with_positive": sorted(positive_sequences),
                              "sequences_with_negative": sorted(negative_sequences)}
    return {"schema_version": "SHIELD_VIO_DEVELOPMENT_PREFLIGHT_V1",
            "dataset": dataset, "estimator": estimator, "horizon_seconds": horizon,
            "failure_config_sha256": expected_hash, "confirmatory": False,
            "test_partition_loaded": False, "partitions": reports, "blockers": blockers,
            "minimum_data_checks_pass": not blockers, "training_authorized": False,
            "claim_boundary": "Necessary data checks only; review provenance, event diversity, condition confounding and protocol before fitting."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artifacts-root", type=Path, required=True)
    parser.add_argument("--split-config", type=Path, default=Path("configs/paper/public_dataset_splits.yaml"))
    parser.add_argument("--failure-config", type=Path, default=Path("configs/paper/failure_primary_v3.yaml"))
    parser.add_argument("--dataset", default="euroc")
    parser.add_argument("--estimator", default="openvins")
    parser.add_argument("--horizon-seconds", type=float, default=2.0)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = assess(args.artifacts_root, args.split_config, args.failure_config,
                    dataset=args.dataset, estimator=args.estimator, horizon=args.horizon_seconds)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))
    if not report["minimum_data_checks_pass"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
