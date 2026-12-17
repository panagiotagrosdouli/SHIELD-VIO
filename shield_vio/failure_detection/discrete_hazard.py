"""Discrete conditional failure hazards with explicit right-censoring."""
from __future__ import annotations
import numpy as np


def hazard_targets(labels, eligible):
    """Known interval outcomes only, up to first event or unsupported horizon.

    A row with event in bin j contributes survival in earlier bins and one event
    in j. A missing earlier observation censors the remainder; never interpret
    an unavailable label as a negative. All horizons describe the same onset.
    """
    y,m=np.asarray(labels),np.asarray(eligible)
    if y.ndim!=2 or y.shape!=m.shape or y.dtype!=np.bool_ or m.dtype!=np.bool_ or y.shape[1]<2:
        raise ValueError("aligned boolean horizon matrices required")
    observed_positive=np.maximum.accumulate(y&m,axis=1)
    if np.any(observed_positive & m & ~y):
        raise ValueError("non-nested observed labels")
    prefix=np.logical_and.accumulate(m,axis=1)
    prior=np.column_stack((np.zeros(len(y),dtype=bool),observed_positive[:,:-1]))
    at_risk=prefix & ~prior
    return y & at_risk,at_risk


def cumulative_risk(hazards):
    h=np.asarray(hazards,float)
    if h.ndim<1 or h.shape[-1]<2 or not np.isfinite(h).all() or np.any((h<0)|(h>1)):
        raise ValueError("finite conditional hazards in [0,1] required")
    return 1-np.cumprod(1-h,axis=-1)
