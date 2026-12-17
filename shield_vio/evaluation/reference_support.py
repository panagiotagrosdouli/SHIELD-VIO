"""Evaluation-only continuous reference support, without interpolating across gaps."""
from __future__ import annotations

import numpy as np


def _timestamps(values, name):
    t = np.asarray(values)
    if t.ndim != 1 or t.dtype.kind not in "iu" or not len(t):
        raise ValueError(f"{name}: nonempty integer nanosecond vector required")
    if np.any(t < 0) or np.any(t > np.iinfo(np.int64).max):
        raise ValueError(f"{name}: timestamps out of range")
    t = t.astype(np.int64)
    if np.any(t[1:] <= t[:-1]):
        raise ValueError(f"{name}: timestamps must strictly increase")
    return t


def continuous_reference_support(reference_ns, query_ns, *, max_gap_ns, horizons_ns=()):
    """Return segment IDs and future-window support on the query grid.

    The interval [query, query+horizon] must lie inside one contiguous
    reference segment. No extrapolation or interpolation across missing gaps.
    This is only an observability mask, not a pose association or failure label.
    """
    t = _timestamps(reference_ns, "reference")
    q = _timestamps(query_ns, "query")
    if not isinstance(max_gap_ns, (int, np.integer)) or max_gap_ns <= 0:
        raise ValueError("positive integer gap limit required")
    limits = tuple(horizons_ns)
    if any(not isinstance(h, (int, np.integer)) or h <= 0 for h in limits) or len(set(limits)) != len(limits):
        raise ValueError("unique positive integer horizons required")
    cuts = np.flatnonzero(np.diff(t) > max_gap_ns) + 1
    begins = t[np.r_[0, cuts]]
    ends = t[np.r_[cuts-1, len(t)-1]]
    # Avoid adding the horizon to epoch-scale timestamps; subtraction is exact.
    j = np.searchsorted(begins, q, side="right") - 1
    safe = np.maximum(j, 0)
    valid = (j >= 0) & (q <= ends[safe])
    ids = np.where(valid, j, -1)
    remaining = np.where(valid, ends[safe]-q, -1)
    return ids, {int(h): valid & (remaining >= h) for h in limits}, np.column_stack((begins, ends))


def coverage_receipt(reference_ns, query_ns, *, max_gap_ns, horizons_ns):
    ids, masks, segments = continuous_reference_support(reference_ns, query_ns,
        max_gap_ns=max_gap_ns, horizons_ns=horizons_ns)
    return {"max_reference_gap_ns": int(max_gap_ns), "query_count": len(ids),
            "reference_segments": segments.tolist(), "point_supported_count": int((ids >= 0).sum()),
            "horizon_supported_counts": {str(h): int(mask.sum()) for h, mask in masks.items()},
            "evaluation_only": True, "pose_accuracy_validated": False}
