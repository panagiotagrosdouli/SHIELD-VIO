"""Causal covariance-growth diagnostic on the same pinned real training snapshot."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from scripts.audit_baseline_signal_support import signal_score
from scripts.audit_diversity_matrix import HORIZONS
from scripts.audit_real_train_covariance import collect, metrics, SEQUENCES
from scripts.materialize_predictor_corpus import SPLIT
from shield_vio.datasets.splits import load_paper_split
from shield_vio.experiments.split_safe_development import load_canonical_prediction_run


def causal_growth(timestamps, values, valid, *, lag_ns=1_000_000_000, tolerance_ns=100_000_000):
    """Log covariance ratio per elapsed second, using only observations at or before t."""
    t = np.asarray(timestamps, dtype=np.int64)
    x = np.asarray(values, dtype=float)
    ok = np.asarray(valid, dtype=bool)
    if (t.ndim != 1 or x.shape != t.shape or ok.shape != t.shape or not len(t)
            or np.any(np.diff(t) <= 0) or lag_ns <= 0 or tolerance_ns < 0):
        raise ValueError("invalid causal history inputs")
    if np.any(~np.isfinite(x[ok])):
        raise ValueError("valid covariance must be finite")
    past = np.searchsorted(t, t - lag_ns, side="right") - 1
    safe = np.maximum(past, 0)
    elapsed = t - t[safe]
    available = ((past >= 0) & ok & ok[safe] & (x > 0) & (x[safe] > 0)
                 & (elapsed >= lag_ns) & (elapsed <= lag_ns + tolerance_ns))
    score = np.full(len(t), np.nan)
    score[available] = (np.log(x[available]) - np.log(x[safe[available]])) / (elapsed[available] * 1e-9)
    return score, available


def verify_prefix(t, x, valid, score, observed):
    # Recompute after truncation at multiple positions to verify prefix invariance.
    for n in sorted({1, len(t)//4, len(t)//2, 3*len(t)//4, len(t)} - {0}):
        s, v = causal_growth(t[:n], x[:n], valid[:n])
        if not np.array_equal(v, observed[:n]) or not np.array_equal(s, score[:n], equal_nan=True):
            raise ValueError("causal prefix mismatch")


def summarize(rows):
    if not rows:
        raise ValueError("missing runs")
    labels = np.concatenate([r[0] for r in rows])
    raw = np.concatenate([r[1] for r in rows])
    growth = np.concatenate([r[2] for r in rows])
    return {"eligible": sum(r[3] for r in rows), "raw_supported": sum(r[4] for r in rows),
            "common_support": len(labels), "common_support_positive": int(labels.sum()),
            "raw_on_common_support": metrics(labels, raw), "growth_on_common_support": metrics(labels, growth)}


def assess(root: Path):
    records = collect(root)
    split = load_paper_split(SPLIT)
    horizons = {}
    for h in HORIZONS:
        rows, groups, details = [], {}, []
        for sequence, path in records:
            run = load_canonical_prediction_run(path, paper_split=split, requested_split="train",
                horizon_seconds=h, expected_dataset="euroc", expected_sequence=sequence,
                expected_estimator="openvins")
            raw, valid = signal_score(run.features, run.feature_names, "estimator.covariance_trace", 1)
            growth, observed = causal_growth(run.timestamps_ns, raw, valid)
            verify_prefix(run.timestamps_ns, raw, valid, growth, observed)
            common = run.eligible_mask & valid & observed
            row = (run.labels[common], raw[common], growth[common],
                   int(run.eligible_mask.sum()), int((run.eligible_mask & valid).sum()))
            rows.append(row)
            groups.setdefault(sequence, []).append(row)
            details.append({"sequence": sequence, "condition": run.degradation_condition,
                            "seed": run.seed, **summarize([row])})
        horizons[str(h)] = {"pooled": summarize(rows),
                            "by_sequence": {seq: summarize(group) for seq, group in groups.items()},
                            "runs": details}
    return {"schema_version": "SHIELD_VIO_CAUSAL_COVARIANCE_DIAGNOSTIC_V1",
            "source_sequences": list(SEQUENCES), "distinct_runs": len(records),
            "lag_seconds": 1.0, "max_lag_excess_seconds": 0.1,
            "prefix_invariance_checked": True, "horizons": horizons,
            "training_authorized": False, "confirmatory": False, "test_partition_loaded": False,
            "model_fitted": False, "threshold_selected": False, "method_selection_authorized": False,
            "claim_boundary": "Exploratory train-only comparison of fixed raw covariance and causal log growth on identical observable windows. Lag chosen as engineering diagnostic, not optimized. Neither method selected, no calibrated probability or independent sequence inference."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = assess(args.root)
    args.output.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({h: {k: v[k] for k in ("pooled", "by_sequence")}
                      for h, v in report["horizons"].items()}, indent=2))


if __name__ == "__main__":
    main()
