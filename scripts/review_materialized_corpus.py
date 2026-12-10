"""Join materialized real corpus integrity, event support and signal coverage without fitting."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from scripts.audit_baseline_signal_support import SIGNALS, assess as audit_signals
from scripts.audit_development_targets import audit_runs
from scripts.audit_event_diversity import HORIZONS, ROLES, review
from scripts.audit_diversity_matrix import items
from scripts.materialize_predictor_corpus import PARTIAL
from scripts.resolve_stereo_episode import resolve


def expected_identities(partial):
    design = PARTIAL if partial else [(r["sequence"], r["episode_id"]) for r in items()]
    sequences = {s for s, _ in design}
    expected = set()
    for seq in sequences:
        legacy = resolve(seq, "legacy_noise")
        expected.add((seq, "clean", 0, legacy["split"]))
        expected.add((seq, legacy["condition"], legacy["episode"]["seed"], legacy["split"]))
    for seq, episode in design:
        selected = resolve(seq, episode)
        expected.add((seq, selected["condition"], selected["episode"]["seed"], selected["split"]))
    return expected


def summarize(targets, signals, *, partial):
    target_keys = {(r["key"][1], r["key"][3], r["key"][4], r["split"]) for r in targets["runs"]}
    signal_keys = {(r["sequence"], r["condition"], r["seed"], r["split"]) for r in signals["runs"]}
    if (target_keys != expected_identities(partial) or signal_keys != target_keys
            or len(target_keys) != len(targets["runs"]) or len(signal_keys) != len(signals["runs"])):
        raise ValueError("exact distinct materialized run identities required")
    event_review = review(targets)
    coverage, blockers = {}, []
    if partial:
        blockers.append("partial real fixture; complete matrix required")
    for role in ROLES:
        rows = [r for r in signals["runs"] if r["split"] == role]
        events = event_review["partitions"][role]
        coverage[role] = {}
        if len(events["event_positive_sequences"]) < 2:
            blockers.append(f"{role}: fewer than two event-positive source sequences")
        for h in HORIZONS:
            counts = events["by_horizon"][h]
            if not counts["positive"] or not counts["negative"]:
                blockers.append(f"{role}/{h}s: both target classes required")
            methods = {}
            for method in SIGNALS:
                entries = [r["horizons"][h][method] for r in rows]
                total = sum(r["eligible_rows"] for r in entries)
                observed = sum(r["eligible_observed_rows"] for r in entries)
                positive = sum(r["eligible_positive_observed"] for r in entries)
                negative = sum(r["eligible_negative_observed"] for r in entries)
                if total != counts["eligible"] or positive + negative != observed or observed > total:
                    raise ValueError("signal and target counts disagree")
                methods[method] = {"eligible": total, "observed": observed,
                                   "observed_positive": positive, "observed_negative": negative,
                                   "coverage": observed / total if total else None,
                                   "both_classes_observed": bool(positive and negative)}
            coverage[role][h] = methods
    return {"schema_version": "SHIELD_VIO_FINAL_CORPUS_REVIEW_V1",
            "partial_fixture": partial, "distinct_runs": len(target_keys),
            "event_review": event_review, "signal_coverage": coverage,
            "minimum_review_blockers": blockers, "minimum_review_checks_pass": not blockers,
            "training_authorized": False, "baseline_selection_authorized": False,
            "confirmatory": False, "test_partition_loaded": False,
            "claim_boundary": "Minimum descriptive checks only; even two event-positive sequences per partition do not establish statistical sufficiency. No fitting or model selection."}


def assess(root, receipt_path):
    receipt = json.loads(receipt_path.read_text())
    signals = audit_signals(root, receipt)
    paths = [root / r["relative_path"] for r in receipt["runs"]]
    if set(paths) != {p.parent for p in root.rglob("canonical_manifest.json")}:
        raise ValueError("unexpected canonical paths in materialized corpus")
    targets = audit_runs(paths)
    report = summarize(targets, signals, partial=receipt["partial_fixture"])
    report["materialization_receipt_sha256"] = hashlib.sha256(receipt_path.read_bytes()).hexdigest()
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--receipt", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = assess(args.root, args.receipt)
    args.output.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({k: v for k, v in report.items()
                      if k not in ("event_review", "signal_coverage")}, indent=2))


if __name__ == "__main__":
    main()
