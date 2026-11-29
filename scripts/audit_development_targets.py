#!/usr/bin/env python3
"""Audit eligible binary targets across distinct canonical development runs."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path


def audit_runs(roots: list[Path]) -> dict:
    if not roots:
        raise ValueError("at least one canonical run required")
    seen = set()
    groups = {}
    runs = []
    compatibility = None
    for root in roots:
        manifest = json.loads((root / "manifest.json").read_text())
        split = manifest["split"]
        if split not in ("train", "calibration", "validation") or manifest.get("confirmatory") is not False:
            raise ValueError("development artifacts only")
        key = tuple(manifest[k] for k in ("dataset", "sequence", "estimator", "degradation_condition", "seed"))
        if key in seen:
            raise ValueError(f"duplicate run identity: {key}")
        seen.add(key)
        signature = tuple(manifest[k] for k in ("failure_config_sha256", "feature_schema_sha256"))
        if compatibility is None:
            compatibility = signature
        elif signature != compatibility:
            raise ValueError("incompatible failure definition or feature schema")
        path = root / "prediction_targets.csv"
        if hashlib.sha256(path.read_bytes()).hexdigest() != manifest["artifact_sha256"][path.name]:
            raise ValueError("target checksum mismatch")
        with path.open(newline="", encoding="utf-8") as stream:
            rows = list(csv.DictReader(stream))
        if len(rows) != manifest["samples"]:
            raise ValueError("target row count mismatch")
        counts = {}
        for horizon in manifest["prediction_horizons_seconds"]:
            label = f"failure_within_{horizon}s"
            eligible = f"eligible_{horizon}s"
            pos = neg = excluded = 0
            for row in rows:
                if row[eligible] not in ("0", "1"):
                    raise ValueError("invalid eligibility flag")
                if row[eligible] == "0":
                    excluded += 1
                elif row[label] == "1":
                    pos += 1
                elif row[label] == "0":
                    neg += 1
                else:
                    raise ValueError("nonbinary eligible label")
            counts[str(horizon)] = {"positive": pos, "negative": neg, "excluded": excluded}
            aggregate = groups.setdefault(split, {}).setdefault(str(horizon), {
                "positive": 0, "negative": 0, "excluded": 0, "runs": 0,
                "runs_with_positive": 0, "runs_with_negative": 0,
            })
            aggregate["positive"] += pos
            aggregate["negative"] += neg
            aggregate["excluded"] += excluded
            aggregate["runs"] += 1
            aggregate["runs_with_positive"] += int(pos > 0)
            aggregate["runs_with_negative"] += int(neg > 0)
        runs.append({"key": list(key), "split": split, "failure_events": manifest["failure_events"], "counts": counts})
    for horizons in groups.values():
        for value in horizons.values():
            total = value["positive"] + value["negative"]
            value["positive_fraction"] = value["positive"] / total if total else None
            value["both_classes_present"] = bool(value["positive"] and value["negative"])
    return {"confirmatory": False, "runs": runs, "by_split": groups,
            "claim_boundary": "Descriptive window counts only; not independent replicates or proof of training readiness."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("roots", nargs="+", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = audit_runs(args.roots)
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
