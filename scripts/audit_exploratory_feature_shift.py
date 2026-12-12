"""Post-pilot diagnostic: reproduce archived scores, quantify feature shift, test fixed ablations.

Development only. All candidates are exploratory after inspecting the first validation pilot.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

from scripts.review_materialized_corpus import assess
from scripts.run_exploratory_risk_pilot import (
    FEATURES, HORIZONS, RECEIPT_SHA, SEQUENCES, SPLIT, feature_matrix, probability_metrics, ranking,
)
from shield_vio.evaluation.protocol_warning_metrics import exact_validation_threshold, prepare_warning_run
from shield_vio.experiments.split_safe_development import load_development_runs
from shield_vio.failure_detection.baselines import LogisticFailureDetector
from shield_vio.failure_detection.calibration import PlattCalibrator

VARIANTS = (
    ("P-LOG-NO-GYRO-BIAS", FEATURES[:-1], False),
    ("P-LOG-CLIPPED", FEATURES, True),
    ("P-LOG-COV-PAIR", FEATURES[:2], False),
)


def fit_clip_bounds(train):
    train = np.asarray(train, dtype=float)
    if train.ndim != 2 or not len(train) or not np.isfinite(train).all():
        raise ValueError("invalid training matrix")
    return np.quantile(train, 0.01, axis=0), np.quantile(train, 0.99, axis=0)


def reliability(labels, probabilities):
    y = np.asarray(labels, dtype=bool)
    p = np.asarray(probabilities, dtype=float)
    if (y.ndim != 1 or y.shape != p.shape or not len(y) or not np.isfinite(p).all()
            or np.any((p < 0) | (p > 1))):
        raise ValueError("invalid calibration inputs")
    indices = np.minimum((p * 10).astype(int), 9)
    rows, ece = [], 0.0
    for b in range(10):
        mask = indices == b
        n = int(mask.sum())
        mean_p = float(p[mask].mean()) if n else None
        rate = float(y[mask].mean()) if n else None
        if n:
            ece += n / len(y) * abs(mean_p - rate)
        rows.append({"lower": b / 10, "upper": (b + 1) / 10,
                     "count": n, "mean_probability": mean_p, "positive_fraction": rate})
    return {"ece_10_equal_width": ece, "reliability": rows}


def shift_summary(x, mean, scale, train_min, train_max, weights):
    z = (x - mean) / scale
    return {name: {"median_training_z": float(np.median(z[:, j])),
                   "abs_z_gt_10_fraction": float(np.mean(np.abs(z[:, j]) > 10)),
                   "outside_training_range_fraction": float(np.mean(
                       (x[:, j] < train_min[j]) | (x[:, j] > train_max[j]))),
                   "median_logit_contribution": float(np.median(z[:, j] * weights[j]))}
            for j, name in enumerate(FEATURES)}


def pool(runs, names):
    return np.concatenate([feature_matrix(r, names)[r.eligible_mask] for r in runs])


def labels(runs):
    return np.concatenate([r.labels[r.eligible_mask] for r in runs])


def summarize(runs, scores, h):
    y = labels(runs)
    p = np.concatenate([s[r.eligible_mask] for r, s in zip(runs, scores, strict=True)])
    prepared = [prepare_warning_run(r.timestamps_ns, s, r.events, r.eligible_mask, h)
                for r, s in zip(runs, scores, strict=True)]
    return {**ranking(y, p), **probability_metrics(y, p), **reliability(y, p),
            "operating_point": exact_validation_threshold(prepared)}


def run(root, receipt, pilot, output):
    if hashlib.sha256(receipt.read_bytes()).hexdigest() != RECEIPT_SHA:
        raise ValueError("unexpected materialization receipt")
    review = assess(root, receipt)
    if (review["partial_fixture"] or review["distinct_runs"] != 54
            or not review["minimum_review_checks_pass"] or review["test_partition_loaded"]):
        raise ValueError("exploratory readiness gate failed")
    prior = json.loads((pilot / "pilot_report.json").read_text())
    if (prior.get("schema_version") != "SHIELD_VIO_EXPLORATORY_PILOT_V1"
            or prior["confirmatory"] or prior["test_partition_loaded"]
            or prior["receipt_sha256"] != RECEIPT_SHA):
        raise ValueError("unexpected pilot identity")
    output.mkdir(parents=True, exist_ok=False)
    report = {"schema_version": "SHIELD_VIO_EXPLORATORY_SHIFT_DIAGNOSTIC_V1",
              "source_pilot_run": 48947189148, "source_corpus_run": 48946489128,
              "confirmatory": False, "test_partition_loaded": False,
              "model_selection_authorized": False, "receipt_sha256": RECEIPT_SHA,
              "claim_boundary": "Post-hoc exploratory variants on already inspected validation sequences. No confirmatory fitting, ranking claim, or independent test.",
              "horizons": {}}
    for h in HORIZONS:
        runs = load_development_runs(root, SPLIT, dataset="euroc", estimator="openvins",
                                     horizon_seconds=h, expected_sequences=SEQUENCES)
        if any(len(rs) != 18 for rs in runs.values()):
            raise ValueError("unexpected exploratory partition count")
        train, cal, val = (runs[k] for k in ("train", "calibration", "validation"))
        y_train, y_cal = labels(train), labels(cal)
        x_train = pool(train, FEATURES)
        archived = json.loads((pilot / f"{h:g}s_P-LOG-REDUCED.json").read_text())
        if (tuple(archived["features"]) != FEATURES or archived["fit_split"] != "train"
                or archived["calibration_split"] != "calibration" or archived["confirmatory"]):
            raise ValueError("unexpected model provenance")
        mean, scale, weights = (np.array(archived[k], dtype=float) for k in ("mean", "scale", "weights"))
        expected_scale = np.std(x_train, axis=0)
        expected_scale[expected_scale < 1e-12] = 1.0
        if (not np.allclose(mean, np.mean(x_train, axis=0), rtol=1e-10, atol=1e-12)
                or not np.allclose(scale, expected_scale, rtol=1e-10, atol=1e-12)):
            raise ValueError("archived training normalization mismatch")
        expected_ids = [{"sequence": r.sequence, "condition": r.degradation_condition, "seed": r.seed}
                        for r in val]
        if json.loads((pilot / f"{h:g}s_validation_identities.json").read_text()) != expected_ids:
            raise ValueError("archived prediction identity mismatch")
        archived_detector = LogisticFailureDetector()
        archived_detector.mean, archived_detector.scale, archived_detector.weights = mean, scale, weights
        with np.load(pilot / f"{h:g}s_validation_predictions.npz", allow_pickle=False) as arrays:
            for i, r in enumerate(val):
                for name, value in (("timestamp_ns", r.timestamps_ns), ("labels", r.labels),
                                    ("eligible", r.eligible_mask)):
                    if not np.array_equal(arrays[f"run_{i}_{name}"], value):
                        raise ValueError("archived prediction alignment mismatch")
                expected = archived_detector.predict_proba(feature_matrix(r, FEATURES))
                if not np.allclose(arrays[f"run_{i}_P-LOG-REDUCED-RAW"], expected, rtol=1e-10, atol=1e-12):
                    raise ValueError("archived score reconstruction mismatch")
            prior_scores = {name: tuple(arrays[f"run_{i}_{name}"].copy() for i in range(len(val)))
                            for name in ("P-LOG-COV-PLATT", "P-LOG-REDUCED-RAW", "P-LOG-REDUCED-PLATT")}
        result = {"archived_normalization_and_scores_verified": True,
                  "shift": {role: shift_summary(pool(rs, FEATURES), mean, scale,
                                               x_train.min(axis=0), x_train.max(axis=0), weights[1:])
                            for role, rs in runs.items()},
                  "methods": {name: summarize(val, scores, h) for name, scores in prior_scores.items()}}
        all_predictions = {}
        for name, features, clip in VARIANTS:
            x, c = pool(train, features), pool(cal, features)
            bounds = fit_clip_bounds(x) if clip else None
            if bounds is not None:
                x, c = np.clip(x, *bounds), np.clip(c, *bounds)
            detector = LogisticFailureDetector(iterations=1000).fit(x, y_train)
            calibrator = PlattCalibrator().fit(detector.predict_proba(c), y_cal)
            matrices = tuple(feature_matrix(r, features) for r in val)
            if bounds is not None:
                matrices = tuple(np.clip(m, *bounds) for m in matrices)
            raw = tuple(detector.predict_proba(m) for m in matrices)
            calibrated = tuple(calibrator.predict_proba(p) for p in raw)
            for tag, scores in ((name + "-RAW", raw), (name + "-PLATT", calibrated)):
                result["methods"][tag] = summarize(val, scores, h)
                all_predictions[tag] = scores
            model = {"features": list(features), "clip_bounds": (
                         [v.tolist() for v in bounds] if bounds is not None else None),
                     "mean": detector.mean.tolist(), "scale": detector.scale.tolist(),
                     "weights": detector.weights.tolist(), "calibration": calibrator.to_dict(),
                     "iterations": detector.iterations, "learning_rate": detector.learning_rate,
                     "l2": detector.l2, "fit_split": "train", "calibration_split": "calibration",
                     "confirmatory": False}
            (output / f"{h:g}s_{name}.json").write_text(json.dumps(model, indent=2, allow_nan=False) + "\n")
        report["horizons"][str(h)] = result
        np.savez_compressed(output / f"{h:g}s_predictions.npz", **{
            f"run_{i}_{name}": v for i, r in enumerate(val)
            for name, v in {"timestamp_ns": r.timestamps_ns, "labels": r.labels,
                            "eligible": r.eligible_mask,
                            **{k: s[i] for k, s in all_predictions.items()}}.items()
        })
        (output / f"{h:g}s_identities.json").write_text(json.dumps(expected_ids, indent=2) + "\n")
        print(json.dumps({"horizon": h, "shift": result["shift"],
                          "methods": {k: {x: m[x] for x in ("auprc", "auroc", "brier", "nll", "ece_10_equal_width", "operating_point")}
                                      for k, m in result["methods"].items()}}, allow_nan=False), flush=True)
    (output / "shift_diagnostic_report.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "receipt", "pilot", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    run(args.root, args.receipt, args.pilot, args.output)


if __name__ == "__main__":
    main()
