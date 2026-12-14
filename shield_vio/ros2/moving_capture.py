"""Frozen simulator-only motion profile and evaluation coverage checks."""
from __future__ import annotations

import numpy as np


def command(elapsed_s):
    if 3 <= elapsed_s < 6:
        return 0.12, 0.0
    if 6 <= elapsed_s < 9:
        return 0.12, 0.35
    if 9 <= elapsed_s < 12:
        return 0.12, -0.35
    if 12 <= elapsed_s < 15:
        return 0.12, 0.0
    return 0.0, 0.0


def validate_truth(timestamps, values, start, end):
    t = np.asarray(timestamps, dtype=np.int64)
    x = np.asarray(values, dtype=float)
    if (t.ndim != 1 or len(t) < 2 or x.shape != (len(t), 7)
            or not np.isfinite(x).all() or np.any(np.diff(t) <= 0)
            or t[0] > start or t[-1] < end
            or np.max(np.diff(t)) > 100_000_000):
        raise ValueError("invalid or incomplete independent model pose support")
    if np.max(np.abs(np.linalg.norm(x[:, 3:], axis=1) - 1)) > 1e-3:
        raise ValueError("non-unit model pose quaternion")
    keep = (t >= start) & (t <= end)
    p = x[keep, :3]
    if len(p) < 2:
        raise ValueError("empty pose interval")
    path = float(np.linalg.norm(np.diff(p, axis=0), axis=1).sum())
    if path < 0.5 or path > 3.0:
        raise ValueError("motion not established within expected bench bounds")
    return path
