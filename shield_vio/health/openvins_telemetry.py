"""Versioned research-only MSCKF features on a conservative camera-clock grid."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

# Protect against double-to-integer timestamp roundoff and same-frame lookahead.
# This is an event-time guard, NOT measured wall-clock computation latency.
MIN_LAG_NS = 1_000_000
MAX_AGE_NS = 100_000_000
NAMES = (
    "openvins.cam0_track_observations",
    "openvins.cam1_track_observations",
    "openvins.msckf_candidate_count",
    "openvins.msckf_gated_count",
    "openvins.msckf_gate_rejection_fraction",
    "openvins.msckf_nis_per_dof_mean",
    "openvins.msckf_nis_gate_ratio_max",
    "openvins.msckf_ekf_update_executed",
    "openvins.msckf_compressed_dimension",
)


@dataclass(frozen=True)
class TelemetryFeatures:
    timestamps_ns: np.ndarray
    values: np.ndarray
    valid: np.ndarray
    source_timestamps_ns: np.ndarray


def _ordered(t):
    x = np.asarray(t, dtype=np.int64)
    if x.ndim != 1 or len(x) == 0 or np.any(x < 0) or np.any(np.diff(x) <= 0):
        raise ValueError("timestamps must be strictly increasing and nonnegative")
    return x


def frame_rows(tracks, updates, *, allow_partial_camera=False):
    """Use one stereo frame only; never carry old NIS into a no-gate frame."""
    timestamps = _ordered(sorted({t for t, _ in tracks}))
    if {c for _, c in tracks} != {0, 1}:
        raise ValueError("one camera never observed")
    if not allow_partial_camera and any((int(t), c) not in tracks for t in timestamps for c in (0, 1)):
        raise ValueError("incomplete stereo observations")
    if not set(updates).issubset(set(timestamps)):
        raise ValueError("update without stereo frame")
    values = np.zeros((len(timestamps), len(NAMES)))
    valid = np.zeros_like(values, dtype=bool)
    for i, t in enumerate(timestamps):
        for c in (0, 1):
            if (t, c) in tracks:
                values[i, c] = tracks[t, c]
                valid[i, c] = True
        u = updates.get(t)
        if u is None:
            continue
        nis = u["nis"]
        values[i, 2:4] = [u["candidates"], len(nis)]
        valid[i, 2:4] = True
        if nis:
            values[i, 4:7] = [
                sum(not row[3] for row in nis) / len(nis),
                np.mean([row[1] / row[0] for row in nis]),
                max(row[1] / row[2] for row in nis),
            ]
            valid[i, 4:7] = True
        values[i, 7] = int(u["update"] is not None)
        valid[i, 7] = True
        if u["update"] is not None:
            values[i, 8] = u["update"][1]
            valid[i, 8] = True
    if not np.isfinite(values).all() or np.any(values < 0):
        raise ValueError("invalid derived telemetry values")
    return timestamps, values, valid


def align(grid, source_times, values, valid):
    """Backward as-of join with a 1 ms guard and 100 ms maximum event age.

    The newest qualifying frame alone determines all values and missingness.
    Never use a future row, interpolate or backfill invalid fields from earlier frames.
    """
    t, s = _ordered(grid), _ordered(source_times)
    x, ok = np.asarray(values, dtype=float), np.asarray(valid, dtype=bool)
    if (x.shape != (len(s), len(NAMES)) or ok.shape != x.shape
            or not np.isfinite(x).all() or np.any(x[~ok] != 0)):
        raise ValueError("invalid telemetry matrix")
    j = np.searchsorted(s, t - MIN_LAG_NS, side="right") - 1
    safe = np.maximum(j, 0)
    fresh = (j >= 0) & (t - s[safe] <= MAX_AGE_NS)
    observed = fresh[:, None] & ok[safe]
    return TelemetryFeatures(t, np.where(observed, x[safe], 0.0), observed,
                             np.where(observed, s[safe, None], -1))
