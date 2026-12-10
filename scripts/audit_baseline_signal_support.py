"""Audit baseline signal availability using explicit canonical missingness; no fitting."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

from shield_vio.datasets.splits import load_paper_split
from shield_vio.experiments.split_safe_development import load_canonical_prediction_run
from shield_vio.health.schema import deployable_feature_specs

SPLIT = Path("configs/paper/public_dataset_splits.yaml")
SIGNALS = {"H-COV-TRACE": ("estimator.covariance_trace", 1),
           "H-FEATURE": ("visual.tracked_feature_count", -1),
           "H-NIS": ("estimator.nis", 1),
           "H-SURVIVAL": ("visual.feature_survival_ratio", -1)}


def signal_score(features, names, name, direction):
    """Return scores and a separate valid mask; unavailable values are NaN, never zero."""
    if direction not in (-1, 1):
        raise ValueError("invalid score direction")
    if len(set(names)) != len(names) or name not in names or name + "__missing" not in names:
        raise ValueError("missing or ambiguous feature schema")
    x = np.asarray(features, dtype=float)
    if x.ndim != 2 or x.shape[1] != len(names) or not np.isfinite(x).all():
        raise ValueError("invalid feature matrix")
    missing = x[:, names.index(name + "__missing")]
    if not np.isin(missing, [0, 1]).all():
        raise ValueError("invalid missingness flag")
    values = x[:, names.index(name)]
    if np.any(values[missing == 1] != 0):
        raise ValueError("invalid canonical missing-value encoding")
    valid = missing == 0
    return np.where(valid, direction * values, np.nan), valid


def summarize(run, name, direction):
    score, valid = signal_score(run.features, run.feature_names, name, direction)
    eligible = run.eligible_mask
    observed = valid & eligible
    return {"rows": len(valid), "observed_rows": int(valid.sum()),
            "eligible_rows": int(eligible.sum()), "eligible_observed_rows": int(observed.sum()),
            "eligible_positive_observed": int((observed & run.labels).sum()),
            "eligible_negative_observed": int((observed & ~run.labels).sum()),
            "eligible_missing_fraction": float(1 - observed.sum() / eligible.sum()) if eligible.any() else None,
            "constant_on_eligible_observed": bool(np.unique(score[observed]).size == 1) if observed.any() else None}


def assess(root: Path, receipt: dict):
    if (receipt.get("schema_version") != "SHIELD_VIO_PREDICTOR_CORPUS_RECEIPT_V1"
            or any(receipt.get(k) is not False for k in ("confirmatory", "training_authorized", "test_partition_loaded"))
            or receipt.get("clean_target_summary_mismatches") != []):
        raise ValueError("verified development materialization receipt required")
    specs = deployable_feature_specs()
    schema = tuple(name for spec in specs for name in (spec.name, spec.name + "__missing"))
    if tuple(receipt["ordered_feature_schema"]) != schema:
        raise ValueError("ordered canonical schema mismatch")
    rows = receipt["runs"]
    partial = receipt.get("partial_fixture") is True
    if len(rows) != (4 if partial else 54) or len(rows) != receipt["distinct_runs"]:
        raise ValueError("unexpected corpus size")
    if not partial and receipt.get("complete_expected_corpus") is not True:
        raise ValueError("complete development corpus required")
    keys = set()
    reports = []
    split = load_paper_split(SPLIT)
    for row in rows:
        key = (row["sequence"], row["condition"], row["seed"])
        if key in keys or row["split"] not in ("train", "calibration", "validation"):
            raise ValueError("invalid or duplicate development run")
        keys.add(key)
        expected = Path(row["sequence"]) / row["condition"] / f"seed_{row['seed']}" / "canonical"
        if Path(row["relative_path"]) != expected:
            raise ValueError("unexpected canonical path")
        path = root / expected
        if not path.resolve().is_relative_to(root.resolve()):
            raise ValueError("canonical path outside corpus")
        for file in ("canonical_manifest.json", "manifest.json", "prediction_dataset.csv",
                     "prediction_targets.csv", "failure_events.csv"):
            if hashlib.sha256((path / file).read_bytes()).hexdigest() != row["sha256"][file]:
                raise ValueError("materialization checksum mismatch")
        if partial and (row["sequence"] != "MH_02_easy" or row["split"] != "train"):
            raise ValueError("partial fixture must remain train-only")
        horizons = {}
        for h in (0.5, 1.0, 2.0, 3.0, 5.0):
            run = load_canonical_prediction_run(path, paper_split=split, requested_split=row["split"],
                horizon_seconds=h, expected_dataset="euroc", expected_sequence=row["sequence"],
                expected_estimator="openvins")
            if run.feature_names != schema or (run.degradation_condition, run.seed) != key[1:]:
                raise ValueError("run schema or identity mismatch")
            horizons[str(h)] = {method: summarize(run, *args) for method, args in SIGNALS.items()}
        reports.append({"sequence": key[0], "condition": key[1], "seed": key[2],
                        "split": row["split"], "horizons": horizons})
    # This is descriptive only. No baseline is selected based on validation observations.
    train = [r for r in reports if r["split"] == "train"]
    support = {}
    for method in SIGNALS:
        entries = [r["horizons"]["2.0"][method] for r in train]
        support[method] = {"eligible_observed": sum(r["eligible_observed_rows"] for r in entries),
                           "eligible_total": sum(r["eligible_rows"] for r in entries),
                           "runs_with_signal": sum(r["observed_rows"] > 0 for r in entries),
                           "runs": len(entries)}
    return {"partial_fixture": partial, "distinct_runs": len(reports),
            "train_signal_support_h2": support, "runs": reports,
            "baseline_selection_authorized": False, "training_authorized": False,
            "confirmatory": False, "test_partition_loaded": False,
            "claim_boundary": "Availability only. Missing measurements are not zero-risk predictions. Future comparisons require common eligible support and separate reporting of abstention. No tuning or fitting."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--receipt", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = assess(args.root, json.loads(args.receipt.read_text()))
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({k: v for k, v in result.items() if k != "runs"}, indent=2))


if __name__ == "__main__":
    main()
