import numpy as np
import pytest

from shield_vio.evaluation.prediction_targets import FailureEventIndex
from shield_vio.evaluation.protocol_warning_metrics import (
    exact_validation_threshold, prepare_warning_run, score_threshold,
)


def events(t, onsets):
    onsets = np.array(onsets, dtype=np.int64) * 10**9
    return FailureEventIndex(onsets, onsets, np.isin(t, onsets))


def test_duplicate_warnings_are_not_false_and_exposure_excludes_window():
    t = np.arange(11, dtype=np.int64) * 10**9
    s = np.array([0, 1, 0, 1, 0, 1, 0, 0, 0, 1, 0], dtype=float)
    run = prepare_warning_run(t, s, events(t, [6]), np.ones(11, bool), 3)
    result = score_threshold([run], 0.5)
    assert result["detected"] == 1
    assert result["false_alerts"] == 2  # 1 and 9; crossings at 3 and 5 are warnings
    assert result["nonwarning_seconds"] == pytest.approx(6)
    assert result["false_alarms_per_minute"] == pytest.approx(20)
    assert result["median_lead_seconds"] == 3


def test_overlapping_windows_and_one_alert_one_event():
    t = np.arange(11, dtype=np.int64) * 10**9
    s = np.zeros(11)
    s[4] = 1
    run = prepare_warning_run(t, s, events(t, [6, 8]), np.ones(11, bool), 4)
    result = score_threshold([run], 0.5)
    assert result["events"] == 2 and result["detected"] == 1
    assert result["false_alerts"] == 0
    assert result["nonwarning_seconds"] == pytest.approx(3)


def test_partial_interval_exposure_and_censored_rising_edge():
    t = np.arange(6, dtype=np.int64) * 10**9
    s = np.array([0, 1, 1, 0, 0, 0], float)
    eligible = np.array([1, 0, 1, 1, 1, 1], bool)
    run = prepare_warning_run(t, s, events(t, [4]), eligible, 1.5)
    result = score_threshold([run], 0.5)
    assert result["detected"] == 0 and result["false_alerts"] == 0
    assert result["nonwarning_seconds"] == pytest.approx(1.5)


def test_exact_sweep_matches_exhaustive_raw_thresholds():
    rng = np.random.default_rng(42)
    t = np.arange(30, dtype=np.int64) * 10**9
    scores = [rng.integers(0, 8, size=30).astype(float) for _ in range(3)]
    runs = [prepare_warning_run(t, s, events(t, [10, 13, 23]), rng.random(30) > 0.2, 4)
            for s in scores]
    candidates = np.r_[np.unique(np.concatenate(scores)), np.nextafter(7., np.inf)]
    reports = [score_threshold(runs, x) for x in candidates]
    feasible = [r for r in reports if r["false_alarms_per_minute"] <= 3]
    best = max(feasible, key=lambda r: (r["detected"], r["median_lead_seconds"] or 0,
                                       r["event_precision"], r["threshold"]))
    exact = exact_validation_threshold(runs, max_false_alarms_per_minute=3, chunk_size=2)
    assert exact["detected"] == best["detected"]
    assert exact["threshold"] == best["threshold"]


def test_zero_nonwarning_exposure_is_not_zero_risk():
    t = np.arange(3, dtype=np.int64) * 10**9
    run = prepare_warning_run(t, np.ones(3), events(t, [2]), np.ones(3, bool), 3)
    with pytest.raises(ValueError, match="non-warning"):
        score_threshold([run], 1)
