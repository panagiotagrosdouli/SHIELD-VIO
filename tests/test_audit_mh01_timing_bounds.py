import numpy as np
import pytest

from scripts.audit_mh01_timing_bounds import NS, intersection, offset_bounds
from scripts.audit_stereo_diversity_timing import timing_counts


def test_bounds_match_original_strict_pre_and_inclusive_post():
    t = np.arange(10, 41, dtype=np.int64) * NS
    mask = (t >= 15 * NS) & (t <= 35 * NS)
    lo, hi = offset_bounds(t, mask, 0, 40 * NS, 15, 5, 2)
    assert (lo, hi) == (2 * NS + 1, 15 * NS)
    for offset in (lo - 1, lo, hi, hi + 1):
        # Use a shifted integer origin to avoid float rounding at ns boundaries.
        actual = timing_counts(t, mask, offset, 15, 5, 2, 5)["timing_pass"]
        assert actual == (lo <= offset <= hi)


def test_intersection_reports_no_overlap_and_original_status():
    assert intersection([(1, 5), (3, 8)]) == {
        "lower_offset_ns": 3, "upper_offset_ns": 5,
        "feasible": True, "original_offset_feasible": False,
    }
    assert not intersection([(1, 2), (3, 4)])["feasible"]
    assert intersection([(-2, 0), (0, 3)])["original_offset_feasible"]


def test_sensor_tail_can_make_interval_empty():
    assert not intersection([offset_bounds(
        [10 * NS, 20 * NS, 30 * NS], [True, True, True],
        0, 13 * NS, 10, 5, 1,
    )])["feasible"]


def test_invalid_or_empty_inputs_fail_closed():
    with pytest.raises(ValueError):
        offset_bounds([1, 1], [True, True], 0, 100, 1, 1, 1)
    with pytest.raises(ValueError):
        offset_bounds([1, 2], [False, False], 0, 100, 1, 1, 1)
    with pytest.raises(ValueError):
        intersection([])
