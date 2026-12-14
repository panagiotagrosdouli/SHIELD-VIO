"""Development-only reactive sensor-health proxy, not a calibrated VIO predictor."""
from __future__ import annotations

import numpy as np


def sensor_health(left, right, acceleration):
    images = [np.asarray(im, dtype=float) for im in (left, right)]
    a = np.asarray(acceleration, dtype=float)
    if (any(im.ndim not in (2, 3) or im.size == 0 or not np.isfinite(im).all()
            or np.min(im) < 0 or np.max(im) > 255 for im in images)
            or a.shape != (3,) or not np.isfinite(a).all()):
        raise ValueError("invalid sensor values")
    contrast = [float((im.mean(axis=2) if im.ndim == 3 else im).std()) for im in images]
    visual = float(np.clip(min(contrast) / 30.0, 0, 1))
    inertial = float(np.clip(1 - abs(np.linalg.norm(a) - 9.8) / 10.0, 0, 1))
    return max(1 - visual, 1 - inertial), visual, inertial, contrast


def blackout(image, relative_ns, enabled):
    # The intervention is applied to live received pixels; timestamps are retained.
    return np.zeros_like(image) if enabled and 4_000_000_000 <= relative_ns < 7_000_000_000 else image
