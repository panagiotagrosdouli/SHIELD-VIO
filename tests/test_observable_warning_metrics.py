from __future__ import annotations

import numpy as np

from shield_vio.evaluation.prediction_metrics import event_detection_summary
from shield_vio.evaluation.prediction_targets import FailureEventIndex


def test_observable_recall_retains_total_event_denominator():
    timestamps = np.arange(12, dtype=np.int64) * 1_000_000_000
    events = FailureEventIndex(
        np.array([4, 10], dtype=np.int64) * 1_000_000_000,
        np.array([5, 11], dtype=np.int64) * 1_000_000_000,
        np.isin(np.arange(12), [4, 5, 10, 11]),
    )
    summary = event_detection_summary(
        timestamps, np.isin(np.arange(12), [2, 8]), events,
        warning_horizon_seconds=2.0,
        eligible_mask=~np.isin(np.arange(12), [8, 9]),
    )
    assert summary.event_count == 2
    assert summary.detected_events == 1
    assert summary.missed_events == 1
    assert summary.event_recall == 0.5
    assert summary.observable_event_count == 1
    assert summary.unobservable_event_count == 1
    assert summary.observable_event_recall == 1.0
    assert summary.false_alerts == 0


def test_observable_recall_is_undefined_without_opportunity():
    timestamps = np.arange(4, dtype=np.int64) * 1_000_000_000
    events = FailureEventIndex(
        np.array([2_000_000_000]), np.array([3_000_000_000]),
        np.array([False, False, True, True]),
    )
    summary = event_detection_summary(
        timestamps, np.zeros(4, dtype=bool), events,
        warning_horizon_seconds=2.0, eligible_mask=np.zeros(4, dtype=bool),
    )
    assert summary.observable_event_count == 0
    assert summary.unobservable_event_count == 1
    assert summary.observable_event_recall is None
    assert summary.event_recall == 0.0
