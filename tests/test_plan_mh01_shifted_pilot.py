import pytest

from scripts.audit_mh01_timing_bounds import ARCHIVE_SHA, ARTIFACT_ID, NS
from scripts.plan_mh01_shifted_pilot import selection, shifted_episode


def report():
    return {
        "common_offset": {"lower_offset_ns": 4_955_000_001,
                          "upper_offset_ns": 97_955_000_000, "feasible": True},
        "checks": [{}] * 80, "zip_sha256": ARCHIVE_SHA, "artifact_id": ARTIFACT_ID,
        "schedule_selected": False, "test_partition_loaded": False,
    }


def test_shift_preserves_duration_and_other_parameters():
    original = {"start_s": 60, "end_s": 75, "duration_s": 15, "seed": 1}
    assert shifted_episode(original) == {
        "start_s": 70, "end_s": 85, "duration_s": 15, "seed": 1,
    }
    assert original["start_s"] == 60


def test_pinned_pilot_is_train_only():
    selected = selection(report())
    assert selected["sequence"] == "MH_01_easy"
    assert selected["split"] == "train"
    assert selected["episode"]["id"] == "bias_drift_medium"
    assert selected["timing_offset_s"] == 10
    assert not selected["training_authorized"]
    assert not selected["corpus_extended"]


def test_insufficient_margin_or_test_access_rejected():
    r = report()
    r["common_offset"]["lower_offset_ns"] = 5 * NS + 1
    with pytest.raises(ValueError):
        selection(r)
    r = report()
    r["test_partition_loaded"] = True
    with pytest.raises(ValueError):
        selection(r)
