#!/usr/bin/env python3
"""Compare causal features and labels on matched pre-injection timestamps.

Diagnostic only: the intervention receipt is never an input to a predictor.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

from shield_vio.datasets.splits import load_paper_split
from shield_vio.experiments.split_safe_development import load_canonical_prediction_run


def audit(clean: Path, degraded: Path, receipt: Path, split_config: Path,
          failure_config: Path, horizon: float = 2.0) -> dict:
    metadata = json.loads(receipt.read_text())
    if (metadata.get("confirmatory") is not False
            or metadata.get("predictor_input") is not False
            or metadata.get("episode_clock") != "seconds_since_first_imu_sample"
            or metadata.get("timestamps_preserved") is not True
            or metadata.get("perturbed_samples", 0) <= 0):
        raise ValueError("invalid development perturbation receipt")
    start = int(metadata["origin_ns"]) + round(float(metadata["episode"]["start_s"]) * 1e9)
    manifests = [json.loads((p / "manifest.json").read_text()) for p in (clean, degraded)]
    left, right = manifests
    identity = ("dataset", "sequence", "estimator", "split", "failure_config_sha256",
                "feature_schema_sha256")
    if any(left[k] != right[k] for k in identity):
        raise ValueError("pair identity mismatch")
    if left["sequence"] != metadata["source_sequence"] or left["degradation_condition"] != "clean":
        raise ValueError("expected matched clean reference")
    episode = metadata["episode"]
    expected_condition = (f'{episode["kind"]}_severity_{float(episode["severity"])}'
                          f'_start_{float(episode["start_s"])}_duration_{float(episode["duration_s"])}')
    if right["degradation_condition"] != expected_condition or right["seed"] != episode["seed"]:
        raise ValueError("degraded identity does not match receipt")
    expected_hash = hashlib.sha256(failure_config.read_bytes()).hexdigest()
    if any(m.get("failure_definition_id") != "SHIELD_VIO_FAILURE_V3"
           or m["failure_config_sha256"] != expected_hash for m in manifests):
        raise ValueError("expected unchanged development V3 definition")
    split = load_paper_split(split_config)
    runs = [load_canonical_prediction_run(
        p, paper_split=split, requested_split=left["split"], horizon_seconds=horizon,
        expected_dataset=left["dataset"], expected_sequence=left["sequence"],
        expected_estimator=left["estimator"],
    ) for p in (clean, degraded)]
    a, b = runs
    if a.feature_names != b.feature_names:
        raise ValueError("ordered feature schema mismatch")
    common, ia, ib = np.intersect1d(a.timestamps_ns, b.timestamps_ns, return_indices=True)
    mask = common < start
    if not mask.any():
        raise ValueError("no matched pre-injection samples")
    ia, ib, times = ia[mask], ib[mask], common[mask]
    x, y = a.features[ia], b.features[ib]
    same = np.isclose(x, y, rtol=1e-8, atol=1e-10)
    differences = [
        {"feature": name, "different_rows": int((~same[:, j]).sum()),
         "max_absolute_difference": float(np.max(np.abs(x[:, j] - y[:, j])))}
        for j, name in enumerate(a.feature_names) if not same[:, j].all()
    ]
    # A future target may legitimately change shortly before injection.
    # Restrict label comparisons to horizons ending strictly before intervention.
    horizon_mask = times + round(horizon * 1e9) < start
    ea, eb = a.eligible_mask[ia], b.eligible_mask[ib]
    eligible = horizon_mask & ea & eb
    report = {
        "schema_version": "SHIELD_VIO_PREINJECTION_AUDIT_V1",
        "confirmatory": False, "training_eligible": False, "test_partition_loaded": False,
        "sequence": a.sequence, "estimator": a.estimator, "horizon_seconds": horizon,
        "injection_start_ns": start, "matched_preinjection_samples": int(len(times)),
        "unmatched_clean_preinjection_samples": int((a.timestamps_ns < start).sum() - len(times)),
        "unmatched_degraded_preinjection_samples": int((b.timestamps_ns < start).sum() - len(times)),
        "feature_rtol": 1e-8, "feature_atol": 1e-10,
        "rows_with_feature_difference": int((~same.all(axis=1)).sum()),
        "feature_differences": differences,
        "horizon_ending_before_injection_samples": int(horizon_mask.sum()),
        "eligibility_disagreements": int((horizon_mask & (ea != eb)).sum()),
        "jointly_eligible_preinjection_targets": int(eligible.sum()),
        "label_disagreements": int((eligible & (a.labels[ia] != b.labels[ib])).sum()),
        "clean_event_onsets_s": [(int(t) - start) * 1e-9 for t in a.events.onsets_ns],
        "degraded_event_onsets_s": [(int(t) - start) * 1e-9 for t in b.events.onsets_ns],
        "claim_boundary": "Descriptive paired diagnostic; event persistence, alignment and censoring may affect retrospective labels. Feature equality is not proof of no leakage.",
    }
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--clean", type=Path, required=True)
    parser.add_argument("--degraded", type=Path, required=True)
    parser.add_argument("--receipt", type=Path, required=True)
    parser.add_argument("--split-config", type=Path, default=Path("configs/paper/public_dataset_splits.yaml"))
    parser.add_argument("--failure-config", type=Path, default=Path("configs/paper/failure_primary_v3.yaml"))
    parser.add_argument("--horizon-seconds", type=float, default=2.0)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = audit(args.clean, args.degraded, args.receipt, args.split_config,
                   args.failure_config, args.horizon_seconds)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
