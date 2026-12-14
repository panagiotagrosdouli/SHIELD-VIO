import numpy as np
import pytest

from shield_vio.health.openvins_telemetry import NAMES, align, frame_rows


def sample():
    times = (1_000_000_000, 1_050_000_000, 1_100_000_000)
    tracks = {(t, c): (0 if t == times[1] else 20 + c) for t in times for c in (0, 1)}
    updates = {
        times[0]: {"candidates": 4, "nis": [(2, 4.0, 6.0, 1), (4, 8.0, 7.0, 0)], "update": (1, 2)},
        times[1]: {"candidates": 0, "nis": [], "update": None},
    }
    return frame_rows(tracks, updates)


def test_native_semantics_and_missingness():
    _, x, valid = sample()
    np.testing.assert_allclose(x[0], [20, 21, 4, 2, 0.5, 2, 8/7, 1, 2])
    assert valid[0].all()
    assert x[1, 0] == 0 and valid[1, 0]
    assert not valid[1, 4:7].any()
    assert x[1, 7] == 0 and valid[1, 7]
    assert not valid[1, 8]
    assert not valid[2, 2:].any()


def test_no_same_frame_future_or_stale_values():
    s, x, ok = sample()
    grid = [s[0], s[0]+999_999, s[0]+1_000_000, s[1]+1_000_000, s[-1]+100_000_001]
    f = align(grid, s, x, ok)
    assert not f.valid[:2].any()
    assert f.valid[2].all()
    assert f.values[3, 0] == 0 and f.valid[3, 0]
    assert not f.valid[3, 4:7].any()
    assert not f.valid[-1].any()
    assert np.all(f.source_timestamps_ns[~f.valid] == -1)


def test_prefix_invariance_and_source_bound():
    s, x, ok = sample()
    t = s + 2_000_000
    full = align(t, s, x, ok)
    prior = align(t[:2], s[:2], x[:2], ok[:2])
    for a, b in ((full.values, prior.values), (full.valid, prior.valid),
                 (full.source_timestamps_ns, prior.source_timestamps_ns)):
        np.testing.assert_array_equal(a[:2], b)
    assert np.all(full.source_timestamps_ns[full.valid] <= np.broadcast_to(t[:, None], full.valid.shape)[full.valid] - 1_000_000)


def test_reject_incomplete_stereo_and_invalid_matrix():
    with pytest.raises(ValueError):
        frame_rows({(1, 0): 3}, {})
    s, x, ok = sample()
    x[~ok] = 9
    with pytest.raises(ValueError):
        align(s, s, x, ok)
    assert len(NAMES) == 9


def test_partial_camera_explicit_mask_and_no_backfill():
    tracks = {(1_000_000_000, 0): 10, (1_000_000_000, 1): 20, (1_050_000_000, 1): 0}
    with pytest.raises(ValueError, match="incomplete stereo"):
        frame_rows(tracks, {})
    t, x, valid = frame_rows(tracks, {}, allow_partial_camera=True)
    assert valid[0, :2].all()
    assert not valid[1, 0] and x[1, 0] == 0
    assert valid[1, 1] and x[1, 1] == 0
    result = align(t + 2_000_000, t, x, valid)
    assert not result.valid[1, 0] and result.source_timestamps_ns[1, 0] == -1
    assert result.valid[1, 1]
