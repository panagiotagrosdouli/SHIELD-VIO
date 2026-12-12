"""Pinned six-sequence exploratory pilot; never a confirmatory or deployment bundle."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

from scripts.review_materialized_corpus import assess
from shield_vio.evaluation.prediction_metrics import auprc, auroc, event_detection_summary
from shield_vio.experiments.split_safe_development import load_development_runs
from shield_vio.failure_detection.baselines import LogisticFailureDetector
from shield_vio.failure_detection.calibration import PlattCalibrator

RECEIPT_SHA = "6d51d98bb85d8dc0edc43d105b57543c29ae6d79f2cb4a48c4956acf6d995627"
SEQUENCES = ("MH_02_easy", "MH_03_medium", "V1_01_easy", "V1_02_medium",
             "V2_01_easy", "V2_02_medium")
HORIZONS = (0.5, 1.0, 2.0, 3.0, 5.0)
FEATURES = ("estimator.covariance_trace", "estimator.covariance_condition_number",
            "inertial.accel_norm_m_s2", "inertial.gyro_norm_rad_s",
            "inertial.accel_bias_norm_m_s2", "inertial.gyro_bias_norm_rad_s",
            "inertial.bias_change")
SPLIT = Path("configs/paper/public_dataset_splits.yaml")


def feature_matrix(run, names):
    indices = [run.feature_names.index(n) for n in names]
    missing = [run.feature_names.index(n + "__missing") for n in names]
    if np.any(run.features[:, missing] != 0):
        raise ValueError("pilot requires observed inputs at every scored timestamp")
    x = run.features[:, indices]
    if not np.isfinite(x).all():
        raise ValueError("nonfinite pilot features")
    return x


def probability_metrics(y, p):
    p = np.clip(np.asarray(p, dtype=float), 1e-12, 1 - 1e-12)
    return {"brier": float(np.mean((p - y) ** 2)),
            "nll": float(-np.mean(y * np.log(p) + (1 - y) * np.log1p(-p)))}


def ranking(y, scores):
    if len(np.unique(y)) != 2:
        return {"auprc": None, "auroc": None}
    return {"auprc": auprc(y, scores), "auroc": auroc(y, scores)}


def threshold_diagnostic(runs, scores, calibration_scores, h):
    # Predeclared finite grid derived only from calibration scores, plus all-off.
    # This pilot is not the exact confirmatory operating-point search.
    candidates = np.unique(np.r_[np.quantile(calibration_scores, np.linspace(0, 1, 101)),
                                 np.nextafter(max(np.max(s) for s in scores), np.inf)])
    eligible_seconds = sum(float(np.sum(np.diff(r.timestamps_ns)[
        (r.eligible_mask & ~r.events.active_mask)[:-1]]) * 1e-9) for r in runs)
    if eligible_seconds <= 0:
        raise ValueError("no eligible monitoring time")
    feasible = []
    for threshold in candidates:
        summaries = [event_detection_summary(r.timestamps_ns, s >= threshold, r.events,
                     warning_horizon_seconds=h, eligible_mask=r.eligible_mask)
                     for r, s in zip(runs, scores, strict=True)]
        false = sum(s.false_alerts for s in summaries)
        detected = sum(s.detected_events for s in summaries)
        events = sum(s.event_count for s in summaries)
        rate = false / (eligible_seconds / 60)
        lead = [t for s in summaries for t in s.lead_times_seconds]
        median = float(np.median(lead)) if lead else None
        if rate <= 0.2:
            result = {"threshold": float(threshold), "events": events, "detected": detected,
                      "false_alerts": false, "false_alarms_per_eligible_min": rate,
                      "event_recall": detected / events if events else None,
                      "median_lead_seconds": median, "eligible_seconds": eligible_seconds}
            feasible.append(((detected, median or 0, -false, float(threshold)), result))
    return max(feasible, key=lambda x: x[0])[1]


def run_pilot(root, receipt_path, output):
    if hashlib.sha256(receipt_path.read_bytes()).hexdigest() != RECEIPT_SHA:
        raise ValueError("unapproved exploratory receipt")
    review = assess(root, receipt_path)
    if (review["partial_fixture"] or review["distinct_runs"] != 54
            or not review["minimum_review_checks_pass"] or review["test_partition_loaded"]):
        raise ValueError("exploratory readiness gate failed")
    output.mkdir(parents=True, exist_ok=False)
    report = {"schema_version": "SHIELD_VIO_EXPLORATORY_PILOT_V1",
              "evidence_level": "PUBLIC_DATASET_DEVELOPMENT",
              "confirmatory": False, "test_partition_loaded": False,
              "confirmatory_training_authorized": False,
              "receipt_sha256": RECEIPT_SHA, "features": list(FEATURES),
              "source_sequences": list(SEQUENCES), "horizons": {},
              "claim_boundary": "Exploratory fixed pilot only; no H1-H5 test claims. Correlated windows; validation is not test. Event rate uses eligible time, not the protocol's final non-warning denominator."}
    for h in HORIZONS:
        runs = load_development_runs(root, SPLIT, dataset="euroc", estimator="openvins",
                                     horizon_seconds=h, expected_sequences=SEQUENCES)
        if any(len(rs) != 18 for rs in runs.values()):
            raise ValueError("unexpected exploratory partition count")
        train, cal, val = (runs[k] for k in ("train", "calibration", "validation"))
        y_train, y_cal, y_val = (np.concatenate([r.labels[r.eligible_mask] for r in rs])
                                 for rs in (train, cal, val))
        if any(len(np.unique(y)) != 2 for y in (y_train, y_cal, y_val)):
            raise ValueError("both classes required")
        result = {"validation_rows": len(y_val), "validation_positives": int(y_val.sum()),
                  "prevalence": float(y_val.mean()),
                  "calibration_prevalence_reference": probability_metrics(
                      y_val, np.full(len(y_val), y_cal.mean())), "methods": {}}
        predictions = {}
        raw_cal = np.concatenate([feature_matrix(r, FEATURES[:1])[r.eligible_mask, 0] for r in cal])
        raw_val = tuple(feature_matrix(r, FEATURES[:1])[:, 0] for r in val)
        result["methods"]["H-COV-TRACE"] = {
            **ranking(y_val, np.concatenate([s[r.eligible_mask] for r, s in zip(val, raw_val, strict=True)])),
            "operating_point": threshold_diagnostic(val, raw_val, raw_cal, h)}
        predictions["H-COV-TRACE"] = raw_val
        for method, names in (("P-LOG-COV", FEATURES[:1]), ("P-LOG-REDUCED", FEATURES)):
            x_train, x_cal = (np.concatenate([feature_matrix(r, names)[r.eligible_mask] for r in rs])
                              for rs in (train, cal))
            detector = LogisticFailureDetector(iterations=1000).fit(x_train, y_train)
            cal_raw = detector.predict_proba(x_cal)
            calibrator = PlattCalibrator().fit(cal_raw, y_cal)
            raw = tuple(detector.predict_proba(feature_matrix(r, names)) for r in val)
            calibrated = tuple(calibrator.predict_proba(s) for s in raw)
            for tag, scores, c in ((method + "-RAW", raw, cal_raw),
                                    (method + "-PLATT", calibrated, calibrator.predict_proba(cal_raw))):
                pooled = np.concatenate([s[r.eligible_mask] for r, s in zip(val, scores, strict=True)])
                result["methods"][tag] = {
                    **ranking(y_val, pooled), **probability_metrics(y_val, pooled),
                    "operating_point": threshold_diagnostic(val, scores, c, h)}
                predictions[tag] = scores
            model = {"features": list(names), "weights": detector.weights.tolist(),
                     "mean": detector.mean.tolist(), "scale": detector.scale.tolist(),
                     "iterations": detector.iterations, "learning_rate": detector.learning_rate,
                     "l2": detector.l2, "calibration": calibrator.to_dict(),
                     "fit_split": "train", "calibration_split": "calibration",
                     "confirmatory": False}
            (output / f"{h:g}s_{method}.json").write_text(json.dumps(model, indent=2) + "\n")
        for method, scores in predictions.items():
            detail = {}
            for seq in sorted({r.sequence for r in val}):
                indices = [i for i, r in enumerate(val) if r.sequence == seq]
                y = np.concatenate([val[i].labels[val[i].eligible_mask] for i in indices])
                s = np.concatenate([scores[i][val[i].eligible_mask] for i in indices])
                detail[seq] = {"eligible": len(y), "positive": int(y.sum()), **ranking(y, s)}
            result["methods"][method]["by_sequence"] = detail
        report["horizons"][str(h)] = result
        np.savez_compressed(output / f"{h:g}s_validation_predictions.npz",
                            **{f"run_{i}_{name}": v for i, r in enumerate(val)
                               for name, v in {"timestamp_ns": r.timestamps_ns, "labels": r.labels,
                                               "eligible": r.eligible_mask,
                                               **{k: s[i] for k, s in predictions.items()}}.items()})
        (output / f"{h:g}s_validation_identities.json").write_text(json.dumps(
            [{"sequence": r.sequence, "condition": r.degradation_condition, "seed": r.seed}
             for r in val], indent=2) + "\n")
    (output / "pilot_report.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    print(json.dumps(report, indent=2, allow_nan=False))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "receipt", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    run_pilot(args.root, args.receipt, args.output)


if __name__ == "__main__":
    main()
