"""Fixed exploratory tree reference on the existing development-only corpus."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from sklearn import __version__ as sklearn_version
from sklearn.ensemble import GradientBoostingClassifier

from scripts.review_materialized_corpus import assess
from scripts.run_causal_history_risk_pilot import pooled, run_matrices, summarize
from scripts.run_exploratory_risk_pilot import FEATURES, HORIZONS, RECEIPT_SHA, SEQUENCES, SPLIT
from shield_vio.experiments.split_safe_development import load_development_runs
from shield_vio.failure_detection.baselines import LogisticFailureDetector
from shield_vio.failure_detection.calibration import PlattCalibrator

TREE_PARAMS = dict(n_estimators=50, max_depth=2, learning_rate=0.05,
                   min_samples_leaf=40, subsample=1.0, random_state=1729)


def fit_tree(x, y):
    x, y = np.asarray(x, dtype=float), np.asarray(y)
    if x.ndim != 2 or y.shape != (len(x),) or not np.isfinite(x).all():
        raise ValueError("invalid training matrix")
    if set(np.unique(y)) != {0, 1}:
        raise ValueError("both binary classes required")
    return GradientBoostingClassifier(**TREE_PARAMS).fit(x, y)


def tree_record(model):
    """JSON audit representation of fitted binary gradient boosting, not pickle."""
    return {
        "parameters": TREE_PARAMS, "sklearn_version": sklearn_version,
        "initial_class_prior": model.init_.class_prior_.tolist(),
        "classes": model.classes_.tolist(),
        "trees": [{
            "children_left": estimator.tree_.children_left.tolist(),
            "children_right": estimator.tree_.children_right.tolist(),
            "feature": estimator.tree_.feature.tolist(),
            "threshold": estimator.tree_.threshold.tolist(),
            "value": estimator.tree_.value[:, 0, 0].tolist(),
        } for estimator in model.estimators_[:, 0]],
    }


def run(root, receipt, output):
    if hashlib.sha256(receipt.read_bytes()).hexdigest() != RECEIPT_SHA:
        raise ValueError("unexpected exploratory receipt")
    review = assess(root, receipt)
    if (review["partial_fixture"] or review["distinct_runs"] != 54
            or not review["minimum_review_checks_pass"] or review["test_partition_loaded"]):
        raise ValueError("invalid exploratory corpus")
    output.mkdir(parents=True, exist_ok=False)
    report = {
        "schema_version": "SHIELD_VIO_FIXED_TREE_PILOT_V1",
        "receipt_sha256": RECEIPT_SHA, "features": list(FEATURES),
        "tree_parameters": TREE_PARAMS, "sklearn_version": sklearn_version,
        "confirmatory": False, "test_partition_loaded": False,
        "model_selection_authorized": False, "confirmatory_training_authorized": False,
        "claim_boundary": "Post-hoc exploratory comparison on previously inspected validation.",
        "horizons": {},
    }
    for h in HORIZONS:
        roles = load_development_runs(root, SPLIT, dataset="euroc", estimator="openvins",
                                      horizon_seconds=h, expected_sequences=SEQUENCES)
        if any(len(rs) != 18 for rs in roles.values()):
            raise ValueError("unexpected partition count")
        representations = {k: [run_matrices(r) for r in rs] for k, rs in roles.items()}
        ys = {k: pooled(rs, [r.labels for r in rs]) for k, rs in roles.items()}
        if any(set(np.unique(y)) != {0, 1} for y in ys.values()):
            raise ValueError("both classes required in each partition")
        xs = {k: pooled(rs, [m["RAW"] for m, _ in representations[k]])
              for k, rs in roles.items()}
        val = roles["validation"]
        val_x = [m["RAW"] for m, _ in representations["validation"]]
        predictions = {"H-COV-TRACE": tuple(x[:, 0] for x in val_x)}
        results = {"H-COV-TRACE": summarize(val, predictions["H-COV-TRACE"], h,
                                            probability=False)}
        tree = fit_tree(xs["train"], ys["train"])
        log = LogisticFailureDetector(iterations=1000).fit(xs["train"], ys["train"])
        methods = {
            "GBT": (lambda x: tree.predict_proba(x)[:, 1], tree_record(tree)),
            "LOG": (log.predict_proba, {"weights": log.weights.tolist(),
                    "mean": log.mean.tolist(), "scale": log.scale.tolist(),
                    "iterations": log.iterations, "learning_rate": log.learning_rate,
                    "l2": log.l2}),
        }
        for method, (predict, record) in methods.items():
            cal = PlattCalibrator().fit(predict(xs["calibration"]), ys["calibration"])
            raw = tuple(predict(x) for x in val_x)
            for tag, scores in ((method + "-RAW", raw),
                                (method + "-PLATT", tuple(cal.predict_proba(s) for s in raw))):
                predictions[tag] = scores
                results[tag] = summarize(val, scores, h)
            record.update(features=list(FEATURES), fit_split="train",
                          calibration_split="calibration", calibration=cal.to_dict(),
                          confirmatory=False, model_selection_authorized=False)
            (output / f"{h:g}s_{method}_model.json").write_text(
                json.dumps(record, indent=2, allow_nan=False) + "\n")
        np.savez_compressed(output / f"{h:g}s_predictions.npz", **{
            f"run_{i}_{name}": v for i, r in enumerate(val)
            for name, v in {"timestamp_ns": r.timestamps_ns, "labels": r.labels,
                            "eligible": r.eligible_mask,
                            "common_observed": representations["validation"][i][1],
                            **{k: np.where(representations["validation"][i][1], s[i], np.nan)
                               for k, s in predictions.items()}}.items()
        })
        (output / f"{h:g}s_identities.json").write_text(json.dumps([
            {"sequence": r.sequence, "condition": r.degradation_condition, "seed": r.seed}
            for r in val], indent=2) + "\n")
        report["horizons"][str(h)] = {
            "partition_rows": {k: len(v) for k, v in ys.items()},
            "partition_positives": {k: int(v.sum()) for k, v in ys.items()},
            "methods": results,
        }
    (output / "fixed_tree_report.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "receipt", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    run(args.root, args.receipt, args.output)


if __name__ == "__main__":
    main()
