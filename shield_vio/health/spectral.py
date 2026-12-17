"""Exploratory causal velocity-spectrum features; not a reproduced prior-art detector."""

from __future__ import annotations

import numpy as np


def trailing_velocity_spectrum(
    timestamps_ns: np.ndarray,
    velocity_mps: np.ndarray,
    valid: np.ndarray,
    *,
    samples: int = 32,
    relative_jitter: float = 0.05,
) -> tuple[np.ndarray, np.ndarray]:
    """Return [AC power, normalized spectral entropy] and availability per row.

    Require a contiguous, valid, approximately uniform trailing window. Never
    interpolate across a gap or use future samples. Missing values are NaN.
    DC is removed per axis; axis powers are summed before normalization.
    This is a fixed exploratory reference, not a calibrated probability.
    """
    t = np.asarray(timestamps_ns)
    v = np.asarray(velocity_mps, dtype=float)
    ok = np.asarray(valid, dtype=bool)
    if t.ndim != 1 or t.dtype.kind not in "iu" or len(t) == 0:
        raise ValueError("timestamps must be a nonempty integer vector")
    if v.shape != (len(t), 3) or ok.shape != t.shape:
        raise ValueError("velocity and validity must align with timestamps")
    if np.any(t[1:] <= t[:-1]):
        raise ValueError("timestamps must increase strictly")
    if not isinstance(samples, int) or isinstance(samples, bool) or samples < 4:
        raise ValueError("samples must be an integer >= 4")
    if not np.isfinite(relative_jitter) or not 0 <= relative_jitter < 1:
        raise ValueError("relative_jitter must be in [0, 1)")
    result = np.full((len(t), 2), np.nan)
    available = np.zeros(len(t), dtype=bool)
    for i in range(samples - 1, len(t)):
        start = i - samples + 1
        segment = v[start : i + 1]
        if not np.all(ok[start : i + 1]) or not np.all(np.isfinite(segment)):
            continue
        dt = np.diff(t[start : i + 1]).astype(float)
        median = np.median(dt)
        if np.any(np.abs(dt - median) > relative_jitter * median):
            continue
        centered = segment - np.mean(segment, axis=0)
        power = np.sum(centered**2) / samples
        spectrum = np.sum(np.abs(np.fft.rfft(centered, axis=0)) ** 2, axis=1)[1:]
        # Fold negative-frequency energy into the positive bins except Nyquist.
        spectrum *= 2.0
        if samples % 2 == 0:
            spectrum[-1] *= 0.5
        total = np.sum(spectrum)
        if not np.isfinite(power) or not np.isfinite(total):
            continue
        entropy = 0.0
        if total > 0:
            p = spectrum[spectrum > 0] / total
            entropy = float(-np.sum(p * np.log(p)) / np.log(len(spectrum)))
        result[i] = (power, entropy)
        available[i] = True
    return result, available
