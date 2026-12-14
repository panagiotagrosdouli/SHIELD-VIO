"""Strict source-time validation of simulated stereo and IMU samples."""
from __future__ import annotations

import numpy as np


def exact_pairs(left, right, imu, count=30):
    """Select exact stereo pairs bracketed by IMU, without inventing timestamps."""
    l, r, i = (np.asarray(x, dtype=np.int64) for x in (left, right, imu))
    for values in (l, r, i):
        if values.ndim != 1 or len(values) < 2 or np.any(values < 0) or np.any(np.diff(values) <= 0):
            raise ValueError("source timestamps must strictly increase")
    common = np.intersect1d(l, r, assume_unique=True)
    common = common[(common > i[0]) & (common < i[-1])]
    if count < 2 or len(common) < count:
        raise ValueError("insufficient exact stereo/IMU support")
    selected = common[:count]
    # Require IMU samples in every camera interval, no silent interpolation.
    intervals = np.diff(np.searchsorted(i, selected, side="left"))
    if np.any(intervals == 0):
        raise ValueError("camera interval without IMU support")
    start = np.searchsorted(i, selected[0], side="left") - 1
    end = np.searchsorted(i, selected[-1], side="right") + 1
    return selected, i[start:end]


def decode_image(data, width, height, step, encoding):
    channels = {"rgb8": 3, "bgr8": 3, "mono8": 1}.get(encoding)
    if channels is None or width <= 0 or height <= 0 or step < channels * width:
        raise ValueError("unsupported image format")
    a = np.frombuffer(bytes(data), dtype=np.uint8)
    if len(a) != height * step:
        raise ValueError("image buffer length mismatch")
    a = a.reshape(height, step)[:, :width * channels].reshape(height, width, channels)
    if encoding == "bgr8":
        a = a[:, :, ::-1]
    return a[:, :, 0].copy() if channels == 1 else a.copy()
