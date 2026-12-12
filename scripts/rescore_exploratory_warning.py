"""Rescore pinned validation predictions with corrected warning exposure; no refit."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

from scripts.run_exploratory_risk_pilot import HORIZONS, RECEIPT_SHA, SEQUENCES, SPLIT
from shield_vio.evaluation.protocol_warning_metrics import (
    exact_validation_threshold, prepare_warning_run, score_threshold,
)
from shield_vio.experiments.split_safe_development import load_development_runs


def run(root, receipt, pilot, output):
    if hashlib.sha256(receipt.read_bytes()).hexdigest() != RECEIPT_SHA:
        raise ValueError("unexpected materialization receipt")
    source = json.loads((pilot / "pilot_report.json").read_text())
    if (source.get("schema_version") != "SHIELD_VIO_EXPLORATORY_PILOT_V1"
            or source["confirmatory"] or source["test_partition_loaded"]
            or source["receipt_sha256"] != RECEIPT_SHA):
        raise ValueError("unexpected pilot identity")
    report = {"schema_version": "SHIELD_VIO_PROTOCOL_WARNING_RESCORE_V1",
              "source_pilot_run": 48947189148, "source_corpus_run": 48946489128,
              "confirmatory": False, "test_partition_loaded": False, "refitted": False,
              "scope": "validation-only diagnostic; no model selection or confirmatory threshold seal",
              "horizons": {}}
    for h in HORIZONS:
        validation = load_development_runs(root, SPLIT, dataset="euroc", estimator="openvins",
                                            horizon_seconds=h, expected_sequences=SEQUENCES)["validation"]
        identities = json.loads((pilot / f"{h:g}s_validation_identities.json").read_text())
        if len(validation) != 18 or identities != [
            {"sequence": r.sequence, "condition": r.degradation_condition, "seed": r.seed}
            for r in validation
        ]:
            raise ValueError("validation run identity mismatch")
        with np.load(pilot / f"{h:g}s_validation_predictions.npz", allow_pickle=False) as arrays:
            for i, r in enumerate(validation):
                for name, value in (("timestamp_ns", r.timestamps_ns), ("labels", r.labels),
                                    ("eligible", r.eligible_mask)):
                    if not np.array_equal(arrays[f"run_{i}_{name}"], value):
                        raise ValueError(f"saved validation {name} mismatch")
            results = {}
            for method, original in source["horizons"][str(h)]["methods"].items():
                runs = [prepare_warning_run(r.timestamps_ns, arrays[f"run_{i}_{method}"],
                                           r.events, r.eligible_mask, h)
                        for i, r in enumerate(validation)]
                fixed = score_threshold(runs, original["operating_point"]["threshold"])
                exact = exact_validation_threshold(runs)
                results[method] = {"legacy": original["operating_point"],
                                   "corrected_same_threshold": fixed,
                                   "corrected_exact_validation_search": exact}
            report["horizons"][str(h)] = results
        print(json.dumps({"horizon": h, "methods": results}, allow_nan=False), flush=True)
    output.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "receipt", "pilot", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    run(args.root, args.receipt, args.pilot, args.output)


if __name__ == "__main__":
    main()
