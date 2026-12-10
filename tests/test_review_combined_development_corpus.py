from copy import deepcopy

import pytest

from scripts.audit_diversity_matrix import items
from scripts.audit_event_diversity import HORIZONS
from scripts.review_combined_development_corpus import combined, expected_pair, pilot_check


def row(key, role, events=0):
    return {"key": list(key), "split": role, "failure_events": events,
            "counts": {h: {"positive": 10 * events, "negative": 100, "excluded": 5}
                       for h in HORIZONS}}


def reports():
    rows = []
    for sequence in sorted({r["sequence"] for r in items()}):
        c, n, role = expected_pair(sequence, "legacy_noise")
        rows.extend([row(c, role), row(n, role, 1)])
    baseline = {"minimum_data_checks_pass": True, "valid_pairs": 6,
                "training_authorized": False, "test_partition_loaded": False,
                "confirmatory": False, "targets": {"runs": rows}}
    pairs, degraded = [], []
    for item in items():
        sequence, episode = item["sequence"], item["episode_id"]
        c, d, role = expected_pair(sequence, episode)
        r = row(d, role, 1)
        degraded.append(r)
        pairs.append({**item, "split": role, "confirmatory": False,
                      "training_authorized": False, "test_partition_loaded": False,
                      "paired_targets": {"runs": [row(c, role), r]}})
    matrix = {"matrix_integrity_pass": True, "verified_episodes": 42,
              "blocked": [], "unexpected_entries": [], "runs": pairs,
              "confirmatory": False, "training_authorized": False, "test_partition_loaded": False,
              "degraded_targets_only": {"runs": degraded}}
    return baseline, matrix


def test_combined_counts_deduplicate_clean_and_pilot():
    baseline, matrix = reports()
    result = combined(baseline, matrix)
    assert result["distinct_runs"] == 54
    assert result["clean_controls_not_counted"] == 42
    assert result["clean_target_summary_review_pass"]
    assert result["pilot_not_added_to_combined_corpus"]
    assert not result["training_authorized"]
    pilot = next(r for r in matrix["runs"] if r["sequence"] == "MH_02_easy"
                 and r["episode_id"] == "bias_drift_medium")
    assert pilot_check(baseline, pilot)["pilot"]["clean_target_summary_matches_baseline"]


def test_clean_target_summary_difference_is_visible():
    baseline, matrix = reports()
    matrix["runs"][0]["paired_targets"]["runs"][0]["counts"]["2.0"]["negative"] += 1
    result = combined(baseline, matrix)
    assert not result["clean_target_summary_review_pass"]
    assert len(result["clean_target_summary_mismatches"]) == 1
    assert not result["training_authorized"]


def test_incomplete_or_inconsistent_matrix_rejected():
    baseline, matrix = reports()
    incomplete = deepcopy(matrix)
    incomplete["runs"].pop()
    with pytest.raises(ValueError, match="identities"):
        combined(baseline, incomplete)
    matrix["degraded_targets_only"]["runs"] = matrix["degraded_targets_only"]["runs"][1:]
    with pytest.raises(ValueError, match="disagree"):
        combined(baseline, matrix)
