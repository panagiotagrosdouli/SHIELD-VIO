import pytest

from scripts.audit_event_diversity import HORIZONS, review


def row(sequence, condition, positive, negative, events, split="train", seed=0):
    return {"key": ["euroc", sequence, "openvins", condition, seed],
            "split": split, "failure_events": events,
            "counts": {h: {"positive": positive, "negative": negative, "excluded": 5}
                       for h in HORIZONS}}


def test_condition_oracle_and_concentration_are_descriptive():
    rows = [row("A", "clean", 0, 90, 0), row("A", "noise", 10, 10, 2),
            row("B", "noise", 0, 20, 0)]
    result = review({"confirmatory": False, "runs": rows})
    train = result["partitions"]["train"]
    h = train["by_horizon"]["2.0"]
    assert h["positive"] == 10
    assert h["negative"] == 120
    assert h["excluded"] == 15
    assert h["privileged_condition_oracle_ap"] == 0.25
    assert h["all_positives_in_degraded"]
    assert train["largest_sequence_event_share"] == 1
    assert train["event_positive_sequences"] == ["A"]
    assert train["zero_event_runs"] == 2
    assert not result["training_authorized"]


def test_no_clean_control_has_no_binary_oracle():
    result = review({"confirmatory": False, "runs": [row("A", "noise", 2, 8, 1)]})
    assert result["partitions"]["train"]["by_horizon"]["2.0"]["privileged_condition_oracle_ap"] is None


def test_duplicate_or_cross_partition_run_rejected():
    a = row("A", "clean", 0, 8, 0)
    b = row("A", "noise", 2, 8, 1, split="validation")
    for rows in ([a, a], [a, b]):
        with pytest.raises(ValueError):
            review({"confirmatory": False, "runs": rows})
