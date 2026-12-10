"""Review combined development target reports without fitting or duplicating controls."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from scripts.audit_diversity_matrix import items
from scripts.audit_event_diversity import review
from scripts.resolve_stereo_episode import resolve


def indexed(rows):
    result = {}
    for row in rows:
        key = tuple(row["key"])
        if key in result:
            raise ValueError(f"duplicate target identity: {key}")
        result[key] = row
    return result


def compare_clean(reference, candidate):
    return (reference["key"] == candidate["key"]
            and reference["split"] == candidate["split"]
            and reference["failure_events"] == candidate["failure_events"]
            and reference["counts"] == candidate["counts"])


def expected_pair(sequence, episode_id):
    selection = resolve(sequence, episode_id)
    return (("euroc", sequence, "openvins", "clean", 0),
            ("euroc", sequence, "openvins", selection["condition"], selection["episode"]["seed"]),
            selection["split"])


def baseline_index(report):
    if (report.get("minimum_data_checks_pass") is not True
            or report.get("valid_pairs") != 6
            or report.get("training_authorized") is not False
            or report.get("test_partition_loaded") is not False
            or report.get("confirmatory") is not False):
        raise ValueError("verified development baseline required")
    rows = indexed(report["targets"]["runs"])
    expected = set()
    for sequence in sorted({r["sequence"] for r in items()}):
        clean, noise, role = expected_pair(sequence, "legacy_noise")
        for key in (clean, noise):
            if key not in rows or rows[key]["split"] != role:
                raise ValueError("baseline identity or split mismatch")
            expected.add(key)
    if set(rows) != expected:
        raise ValueError("unexpected baseline target identities")
    return rows


def inspect_pair(baseline, candidate, sequence, episode_id):
    if any(candidate.get(k) is not False for k in (
            "confirmatory", "training_authorized", "test_partition_loaded")):
        raise ValueError("development pair required")
    if (candidate["sequence"], candidate["episode_id"]) != (sequence, episode_id):
        raise ValueError("episode identity mismatch")
    clean, degraded, role = expected_pair(sequence, episode_id)
    rows = indexed(candidate["paired_targets"]["runs"])
    if (set(rows) != {clean, degraded} or candidate["split"] != role
            or any(r["split"] != role for r in rows.values())):
        raise ValueError("paired targets identity or split mismatch")
    return {"sequence": sequence, "episode_id": episode_id,
            "clean_target_summary_matches_baseline": compare_clean(baseline[clean], rows[clean]),
            "degraded": rows[degraded]}


def pilot_check(baseline_report, pilot):
    baseline = baseline_index(baseline_report)
    result = inspect_pair(baseline, pilot, "MH_02_easy", "bias_drift_medium")
    return {"baseline_runs": len(baseline), "pilot": result,
            "pilot_not_added_to_combined_corpus": True,
            "training_authorized": False, "confirmatory": False, "test_partition_loaded": False,
            "claim_boundary": "Target counts and identity comparison only; not feature or byte equality."}


def combined(baseline_report, matrix):
    baseline = baseline_index(baseline_report)
    if (matrix.get("matrix_integrity_pass") is not True or matrix.get("verified_episodes") != 42
            or matrix.get("blocked") != [] or matrix.get("unexpected_entries") != []
            or any(matrix.get(k) is not False for k in (
                "confirmatory", "training_authorized", "test_partition_loaded"))):
        raise ValueError("complete verified development matrix required")
    candidates = {}
    for row in matrix["runs"]:
        key = row["sequence"], row["episode_id"]
        if key in candidates:
            raise ValueError("duplicate matrix episode")
        candidates[key] = row
    expected = {(r["sequence"], r["episode_id"]) for r in items()}
    if set(candidates) != expected:
        raise ValueError("matrix design identities mismatch")
    comparisons = [inspect_pair(baseline, candidates[key], *key) for key in sorted(expected)]
    new_rows = indexed([c["degraded"] for c in comparisons])
    if new_rows != indexed(matrix["degraded_targets_only"]["runs"]):
        raise ValueError("aggregate degraded targets disagree with paired targets")
    if set(baseline) & set(new_rows):
        raise ValueError("baseline and matrix overlap")
    counts = {**baseline, **new_rows}
    mismatches = [{k: c[k] for k in ("sequence", "episode_id")} for c in comparisons
                  if not c["clean_target_summary_matches_baseline"]]
    return {"expected_distinct_runs": 54, "distinct_runs": len(counts),
            "baseline_runs": len(baseline), "new_degraded_runs": len(new_rows),
            "clean_controls_not_counted": len(comparisons),
            "pilot_not_added_to_combined_corpus": True,
            "clean_target_summary_mismatches": mismatches,
            "clean_target_summary_review_pass": not mismatches,
            "event_diversity": review({"confirmatory": False, "runs": list(counts.values())}),
            "confirmatory": False, "training_authorized": False, "test_partition_loaded": False,
            "claim_boundary": "Descriptive report only. Six source sequence identities remain; 54 runs are not independent samples. Clean target summary agreement is not feature or byte equality. Disagreement requires review; no automatic fitting."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--pilot", type=Path)
    parser.add_argument("--matrix", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if bool(args.pilot) == bool(args.matrix):
        parser.error("select either pilot or matrix report")
    baseline = json.loads(args.baseline.read_text())
    report = (pilot_check(baseline, json.loads(args.pilot.read_text())) if args.pilot
              else combined(baseline, json.loads(args.matrix.read_text())))
    args.output.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({k: v for k, v in report.items() if k != "event_diversity"}, indent=2))


if __name__ == "__main__":
    main()
