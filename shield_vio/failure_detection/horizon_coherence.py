"""Row-local projection of cumulative failure probabilities onto the monotone cone."""
from __future__ import annotations

import numpy as np


def project_horizon_probabilities(probabilities):
    """Equal-weight least-squares isotonic projection along the final axis.

    Each row refers to one decision time and one nested event definition.
    No temporal smoothing, labels, fitting, or missing-value imputation.
    Nonfinite or out-of-range values are rejected, not silently clipped.
    """
    p = np.asarray(probabilities, dtype=float)
    if p.ndim < 1 or p.shape[-1] < 2:
        raise ValueError("at least two ordered horizon probabilities required")
    if not np.isfinite(p).all() or np.any((p < 0) | (p > 1)):
        raise ValueError("finite probabilities in [0,1] required")
    result = np.empty_like(p)
    for x, out in zip(p.reshape(-1, p.shape[-1]), result.reshape(-1, p.shape[-1])):
        levels, sizes = [], []
        for v in x:
            levels.append(float(v))
            sizes.append(1)
            while len(levels) > 1 and levels[-2] > levels[-1]:
                size = sizes[-2] + sizes[-1]
                level = (levels[-2]*sizes[-2] + levels[-1]*sizes[-1])/size
                levels[-2:] = [level]
                sizes[-2:] = [size]
        out[:] = np.repeat(levels, sizes)
    return result
