"""Descriptive causal history feature support/shift on the pinned 54-run development corpus."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

from scripts.review_materialized_corpus import assess
from scripts.run_exploratory_risk_pilot import FEATURES, HORIZONS, RECEIPT_SHA, SEQUENCES, SPLIT
from shield_vio.experiments.split_safe_development import load_development_runs

LAG_NS = 1_000_000_000
MAX_LOOKBACK_ERROR_NS = 100_000_000


def causal_delta(timestamps, values, observed):
    """Current minus last observed grid row at or before t-1s; no interpolation.

    A missing endpoint or more than 100ms lookback staleness yields abstention.
    A run is processed separately and eligibility/labels never enter the transform.
    """
    t = np.asarray(timestamps, dtype=np.int64)
    x = np.asarray(values, dtype=float)
    obs = np.asarray(observed, dtype=bool)
    if (t.ndim != 1 or x.ndim != 2 or x.shape != obs.shape or len(t) != len(x)
            or not len(t) or np.any(np.diff(t) <= 0) or not np.isfinite(x).all()):
        raise ValueError("invalid causal history inputs")
    previous = np.searchsorted(t, t - LAG_NS, side="right") - 1
    safe = np.maximum(previous, 0)
    fresh = (previous >= 0) & (t - t[safe] <= LAG_NS + MAX_LOOKBACK_ERROR_NS)
    valid = fresh[:, None] & obs & obs[safe]
    return np.where(valid, x - x[safe], 0.0), valid


def matrices(run):
    x = run.features[:, [run.feature_names.index(n) for n in FEATURES]]
    missing = run.features[:, [run.feature_names.index(n + "__missing") for n in FEATURES]]
    if not np.isin(missing, [0, 1]).all() or np.any(x[missing == 1] != 0):
        raise ValueError("invalid missingness")
    return x, missing == 0


def describe(train, values):
    if not len(train) or not len(values):
        return {"train_observed": len(train), "observed": len(values),
                "outside_train_range_fraction": None, "abs_training_z_gt_10_fraction": None}
    sd = float(train.std())
    return {"train_observed": len(train), "observed": len(values),
            "train_min": float(train.min()), "train_max": float(train.max()),
            "train_sd": sd, "median": float(np.median(values)),
            "outside_train_range_fraction": float(np.mean((values < train.min()) | (values > train.max()))),
            "abs_training_z_gt_10_fraction": float(np.mean(np.abs((values - train.mean()) / sd) > 10))
            if sd > 1e-12 else None}


def audit(root, receipt):
    if hashlib.sha256(receipt.read_bytes()).hexdigest() != RECEIPT_SHA:
        raise ValueError("unexpected materialized corpus receipt")
    review = assess(root, receipt)
    if (review["partial_fixture"] or review["distinct_runs"] != 54
            or not review["minimum_review_checks_pass"] or review["test_partition_loaded"]):
        raise ValueError("invalid exploratory corpus")
    report = {"sequence_count": 6, "distinct_runs": 54, "lag_ns": LAG_NS,
              "max_lookback_error_ns": MAX_LOOKBACK_ERROR_NS,
              "receipt_sha256": RECEIPT_SHA, "horizons": {},
              "confirmatory": False, "training_authorized": False,
              "test_partition_loaded": False, "model_selection_authorized": False,
              "claim_boundary": "Post-hoc descriptive history support; no fitting or performance claim."}
    for h in HORIZONS:
        runs = load_development_runs(root, SPLIT, dataset="euroc", estimator="openvins",
                                     horizon_seconds=h, expected_sequences=SEQUENCES)
        if any(len(rs) != 18 for rs in runs.values()):
            raise ValueError("unexpected partition count")
        pools = {}
        for role, rs in runs.items():
            pooled = []
            for r in rs:
                x, obs = matrices(r)
                delta, valid = causal_delta(r.timestamps_ns, x, obs)
                # Compare prefix and full-run transforms on identical rows.
                n = len(x) // 2
                d, v = causal_delta(r.timestamps_ns[:n], x[:n], obs[:n])
                if not np.array_equal(d, delta[:n]) or not np.array_equal(v, valid[:n]):
                    raise ValueError("noncausal feature transformation")
                e = r.eligible_mask
                pooled.append((x[e], obs[e], delta[e], valid[e], r.labels[e]))
            pools[role] = tuple(np.concatenate(items) for items in zip(*pooled, strict=True))
        train = pools["train"]
        result = {}
        for role, (x, obs, delta, valid, labels) in pools.items():
            result[role] = {}
            for j, name in enumerate(FEATURES):
                # Compare raw and delta shift on identical per-feature eligible support.
                mask = valid[:, j] & obs[:, j]
                tm = train[3][:, j] & train[1][:, j]
                result[role][name] = {
                    "eligible": len(labels), "common_observed": int(mask.sum()),
                    "common_positive": int((mask & labels).sum()),
                    "common_negative": int((mask & ~labels).sum()),
                    "coverage": float(mask.mean()),
                    "raw": describe(train[0][tm, j], x[mask, j]),
                    "causal_delta": describe(train[2][tm, j], delta[mask, j]),
                }
        report["horizons"][str(h)] = result
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "receipt", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(audit(args.root, args.receipt), indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    main()
