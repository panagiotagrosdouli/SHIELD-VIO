"""Fixed real-data covariance baseline diagnostic on a pinned train-only snapshot.

No fitting, threshold selection, calibration or held-out evaluation.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import yaml

from scripts.audit_baseline_signal_support import signal_score
from scripts.audit_development_targets import audit_runs
from scripts.audit_diversity_matrix import HORIZONS, inspect
from scripts.audit_preinjection_pair import audit
from scripts.audit_stereo_source_receipts import REGISTRY, audit_one
from scripts.materialize_predictor_corpus import FAILURE, SPLIT, load
from scripts.review_combined_development_corpus import compare_clean
from shield_vio.datasets.splits import load_paper_split
from shield_vio.evaluation.prediction_metrics import auprc, auroc
from shield_vio.experiments.split_safe_development import load_canonical_prediction_run
from shield_vio.health.schema import deployable_feature_specs

SEQUENCES = ("MH_02_easy", "V1_01_easy")
EPISODES = ("noise_low_early", "noise_medium_late", "noise_high_early", "noise_high_early_repeat")


def metrics(labels, scores):
    labels = np.asarray(labels, dtype=bool)
    scores = np.asarray(scores, dtype=float)
    if labels.ndim != 1 or scores.shape != labels.shape or not np.isfinite(scores).all():
        raise ValueError("invalid observed scores")
    pos = int(labels.sum())
    neg = len(labels) - pos
    defined = bool(pos and neg)
    return {"positive": pos, "negative": neg, "prevalence": pos / len(labels) if len(labels) else None,
            "auroc": auroc(labels, scores) if defined else None,
            "average_precision": auprc(labels, scores) if defined else None,
            "discrimination_defined": defined}


def collect(root: Path):
    expected = {f"openvins-stereo-{s}" for s in SEQUENCES}
    expected |= {f"openvins-stereo-MH_02_easy-{e}" for e in EPISODES}
    if {p.name for p in root.iterdir()} != expected:
        raise ValueError("exact pinned train snapshot required")
    registry = yaml.safe_load(REGISTRY.read_text())
    records = []
    clean_ref = {}
    for seq in SEQUENCES:
        base = root / f"openvins-stereo-{seq}"
        audit_one(base, seq, registry["sequences"][seq], registry["openvins_revision"])
        clean, noise = (base / k / "canonical_v3" for k in ("clean", "noise"))
        for h in HORIZONS:
            result = audit(clean, noise, base / "degradation_receipt.json", SPLIT, FAILURE, h)
            if (any(result[k] for k in ("unmatched_clean_preinjection_samples",
                    "unmatched_degraded_preinjection_samples", "rows_with_feature_difference",
                    "eligibility_disagreements", "label_disagreements"))
                    or not result["jointly_eligible_preinjection_targets"]):
                raise ValueError("baseline pair consistency failed")
        clean_ref[seq] = audit_runs([clean])["runs"][0]
        load(clean, seq, "legacy_noise", clean=True)
        load(noise, seq, "legacy_noise")
        records.extend([(seq, clean), (seq, noise)])
    for episode in EPISODES:
        seq = "MH_02_easy"
        base = root / f"openvins-stereo-{seq}-{episode}"
        candidate = inspect(base, seq, episode)
        control = next(r for r in candidate["paired_targets"]["runs"] if r["key"][3] == "clean")
        if not compare_clean(clean_ref[seq], control):
            raise ValueError("repeated clean target summary mismatch")
        records.append((seq, base / "noise" / "canonical_v3"))
    return records


def assess(root: Path):
    records = collect(root)
    split = load_paper_split(SPLIT)
    schema = tuple(name for spec in deployable_feature_specs()
                   for name in (spec.name, spec.name + "__missing"))
    horizons = {}
    for h in HORIZONS:
        rows, groups, identities = [], {}, set()
        support = {spec.name: {"observed_eligible": 0, "eligible": 0, "runs_with_signal": 0}
                   for spec in deployable_feature_specs()}
        for sequence, path in records:
            run = load_canonical_prediction_run(path, paper_split=split, requested_split="train",
                    horizon_seconds=h, expected_dataset="euroc", expected_sequence=sequence,
                    expected_estimator="openvins")
            identity = (sequence, run.degradation_condition, run.seed)
            if identity in identities or run.feature_names != schema:
                raise ValueError("duplicate identity or unexpected canonical schema")
            identities.add(identity)
            for name, info in support.items():
                _, valid = signal_score(run.features, run.feature_names, name, 1)
                info["observed_eligible"] += int((valid & run.eligible_mask).sum())
                info["eligible"] += int(run.eligible_mask.sum())
                info["runs_with_signal"] += int(valid.any())
            scores, valid = signal_score(run.features, run.feature_names, "estimator.covariance_trace", 1)
            mask = valid & run.eligible_mask
            y, s = run.labels[mask], scores[mask]
            groups.setdefault(sequence, []).append((y, s))
            rows.append({"sequence": sequence, "condition": run.degradation_condition, "seed": run.seed,
                         "failure_events": len(run.events.onsets_ns), "eligible": int(run.eligible_mask.sum()),
                         "observed_eligible": int(mask.sum()), **metrics(y, s)})
        pooled = [pair for pairs in groups.values() for pair in pairs]
        def pool(pairs):
            return metrics(np.concatenate([p[0] for p in pairs]), np.concatenate([p[1] for p in pairs]))
        horizons[str(h)] = {"pooled": pool(pooled),
                            "by_sequence": {seq: pool(pairs) for seq, pairs in groups.items()},
                            "runs": rows, "feature_support": support}
    return {"schema_version": "SHIELD_VIO_REAL_TRAIN_BASELINE_DIAGNOSTIC_V1",
            "method": "H-COV-TRACE", "score_direction": "larger_is_riskier",
            "distinct_runs": len(records), "source_sequences": list(SEQUENCES),
            "horizons": horizons, "training_authorized": False, "confirmatory": False,
            "test_partition_loaded": False, "threshold_selected": False, "model_fitted": False,
            "claim_boundary": "Exploratory train-only discrimination of fixed raw covariance, not calibrated risk or held-out performance. Two dependent source groups, no ranking or selection claim. Missing scores excluded and support disclosed; one-class metrics undefined."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = assess(args.root)
    args.output.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({k: {x: v[x] for x in ("pooled", "by_sequence")}
                      for k, v in report["horizons"].items()}, indent=2))
    print(json.dumps({k: v for k, v in report.items() if k != "horizons"}, indent=2))


if __name__ == "__main__":
    main()
