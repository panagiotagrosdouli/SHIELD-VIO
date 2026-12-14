"""Fixed post-hoc causal-history pilot on the immutable development corpus."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

from scripts.audit_causal_history_shift import causal_delta, matrices
from scripts.audit_exploratory_feature_shift import reliability
from scripts.review_materialized_corpus import assess
from scripts.run_exploratory_risk_pilot import (
    FEATURES, HORIZONS, RECEIPT_SHA, SEQUENCES, SPLIT, probability_metrics, ranking,
)
from shield_vio.evaluation.protocol_warning_metrics import exact_validation_threshold, prepare_warning_run
from shield_vio.experiments.split_safe_development import load_development_runs
from shield_vio.failure_detection.baselines import LogisticFailureDetector
from shield_vio.failure_detection.calibration import PlattCalibrator

VARIANTS = ("RAW", "DELTA", "RAW-DELTA")


def representations(timestamps, values, observed, eligible):
    delta, valid = causal_delta(timestamps, values, observed)
    common = np.all(observed & valid, axis=1)
    eligible = np.asarray(eligible, dtype=bool)
    if eligible.shape != common.shape or not eligible.any():
        raise ValueError("invalid pilot eligibility")
    # Require identical eligible rows for every method, and a valid previous
    # score for each eligible crossing. Never invent a score after a missing gap.
    previous = np.r_[False, common[:-1]]
    if np.any(eligible & ~(common & previous)):
        raise ValueError("incomplete matched support or crossing predecessor")
    return {"RAW": values, "DELTA": delta, "RAW-DELTA": np.column_stack((values, delta))}, common


def run_matrices(run):
    x, observed = matrices(run)
    return representations(run.timestamps_ns, x, observed, run.eligible_mask)


def pooled(runs, arrays):
    return np.concatenate([a[r.eligible_mask] for r, a in zip(runs, arrays, strict=True)])


def summarize(runs, scores, h, *, probability=True):
    y = pooled(runs, [r.labels for r in runs])
    p = pooled(runs, scores)
    result = ranking(y, p)
    if probability:
        result.update(probability_metrics(y, p))
        result.update(reliability(y, p))
    prepared = [prepare_warning_run(r.timestamps_ns, s, r.events, r.eligible_mask, h)
                for r, s in zip(runs, scores, strict=True)]
    result["operating_point"] = exact_validation_threshold(prepared)
    result["by_sequence"] = {}
    for seq in sorted({r.sequence for r in runs}):
        indices = [i for i, r in enumerate(runs) if r.sequence == seq]
        ys = pooled([runs[i] for i in indices], [runs[i].labels for i in indices])
        ps = pooled([runs[i] for i in indices], [scores[i] for i in indices])
        detail = {"eligible": len(ys), "positive": int(ys.sum()), **ranking(ys, ps)}
        if probability:
            detail.update(probability_metrics(ys, ps))
        result["by_sequence"][seq] = detail
    return result


def feature_names(variant):
    delta = [name + "__causal_delta_1s" for name in FEATURES]
    if variant == "RAW":
        return list(FEATURES)
    if variant == "DELTA":
        return delta
    if variant == "RAW-DELTA":
        return list(FEATURES) + delta
    raise ValueError("unregistered variant")


def run(root, receipt, output):
    if hashlib.sha256(receipt.read_bytes()).hexdigest() != RECEIPT_SHA:
        raise ValueError("unexpected materialized corpus receipt")
    review = assess(root, receipt)
    if (review["partial_fixture"] or review["distinct_runs"] != 54
            or not review["minimum_review_checks_pass"] or review["test_partition_loaded"]):
        raise ValueError("invalid exploratory corpus")
    output.mkdir(parents=True, exist_ok=False)
    report = {
        "schema_version": "SHIELD_VIO_CAUSAL_HISTORY_PILOT_V1",
        "source_corpus_run": 48946489128, "source_shift_run": 49160703467,
        "receipt_sha256": RECEIPT_SHA, "sequence_count": 6, "distinct_runs": 54,
        "confirmatory": False, "confirmatory_training_authorized": False,
        "test_partition_loaded": False, "model_selection_authorized": False,
        "claim_boundary": "Post-hoc exploratory paired comparison; validation already inspected.",
        "horizons": {},
    }
    for h in HORIZONS:
        roles = load_development_runs(root, SPLIT, dataset="euroc", estimator="openvins",
                                      horizon_seconds=h, expected_sequences=SEQUENCES)
        if any(len(rs) != 18 for rs in roles.values()):
            raise ValueError("unexpected exploratory partition count")
        representations_by_role = {role: [run_matrices(r) for r in rs] for role, rs in roles.items()}
        ys = {role: pooled(rs, [r.labels for r in rs]) for role, rs in roles.items()}
        if any(len(np.unique(y)) != 2 for y in ys.values()):
            raise ValueError("both classes required in each partition")
        result = {
            "partition_rows": {k: len(v) for k, v in ys.items()},
            "partition_positives": {k: int(v.sum()) for k, v in ys.items()},
            "calibration_prevalence_reference": probability_metrics(
                ys["validation"], np.full(len(ys["validation"]), ys["calibration"].mean())),
            "methods": {},
        }
        val = roles["validation"]
        validation_repr = representations_by_role["validation"]
        cov = tuple(m["RAW"][:, 0] for m, _ in validation_repr)
        predictions = {"H-COV-TRACE": cov}
        result["methods"]["H-COV-TRACE"] = summarize(val, cov, h, probability=False)
        for variant in VARIANTS:
            train = pooled(roles["train"], [m[variant] for m, _ in representations_by_role["train"]])
            cal = pooled(roles["calibration"], [m[variant] for m, _ in representations_by_role["calibration"]])
            detector = LogisticFailureDetector(iterations=1000).fit(train, ys["train"])
            calibrator = PlattCalibrator().fit(detector.predict_proba(cal), ys["calibration"])
            raw = tuple(detector.predict_proba(m[variant]) for m, _ in validation_repr)
            for tag, scores in ((variant + "-RAW", raw),
                                (variant + "-PLATT", tuple(calibrator.predict_proba(s) for s in raw))):
                result["methods"][tag] = summarize(val, scores, h)
                predictions[tag] = scores
            model = {
                "features": feature_names(variant), "weights": detector.weights.tolist(),
                "mean": detector.mean.tolist(), "scale": detector.scale.tolist(),
                "iterations": detector.iterations, "learning_rate": detector.learning_rate,
                "l2": detector.l2, "calibration": calibrator.to_dict(),
                "fit_split": "train", "calibration_split": "calibration",
                "confirmatory": False, "model_selection_authorized": False,
            }
            (output / f"{h:g}s_{variant}_model.json").write_text(json.dumps(model, indent=2, allow_nan=False) + "\n")
        # Save explicit support. Values outside support must not be used as scores.
        np.savez_compressed(output / f"{h:g}s_predictions.npz", **{
            f"run_{i}_{name}": v for i, r in enumerate(val)
            for name, v in {
                "timestamp_ns": r.timestamps_ns, "labels": r.labels,
                "eligible": r.eligible_mask, "common_observed": validation_repr[i][1],
                **{k: np.where(validation_repr[i][1], s[i], np.nan) for k, s in predictions.items()},
            }.items()
        })
        (output / f"{h:g}s_identities.json").write_text(json.dumps([
            {"sequence": r.sequence, "condition": r.degradation_condition, "seed": r.seed}
            for r in val], indent=2) + "\n")
        report["horizons"][str(h)] = result
        print(json.dumps({"horizon": h, "methods": {
            k: {key: v[key] for key in ("auprc", "auroc", "brier", "operating_point") if key in v}
            for k, v in result["methods"].items()
        }}, allow_nan=False), flush=True)
    (output / "history_pilot_report.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "receipt", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    run(args.root, args.receipt, args.output)


if __name__ == "__main__":
    main()
