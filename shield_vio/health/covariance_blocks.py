"""Dimensionally homogeneous diagonal IMU error-state covariance summaries."""
from __future__ import annotations

import numpy as np

BLOCK_NAMES = ("attitude_rad2", "position_m2", "velocity_m2_s2",
               "gyro_bias_rad2_s2", "accel_bias_m2_s4")


def covariance_block_traces(variances):
    """Trace of each 3-axis block, in OpenVINS q,p,v,bg,ba order.

    This is not a full covariance or a calibrated protection level. Do not
    sum different blocks as a physically meaningful quantity.
    """
    a = np.asarray(variances, dtype=float)
    if a.ndim == 0 or a.shape[-1] != 15 or not np.isfinite(a).all() or np.any(a < 0):
        raise ValueError("expected finite nonnegative 15-state diagonal variances")
    return a.reshape(*a.shape[:-1], 5, 3).sum(axis=-1)


def relative_block_traces(current, reference):
    """Dimensionless ratios with a strictly positive same-unit reference.

    The caller must establish provenance and temporal availability. A matched
    nominal run is an offline control, never a deployment-time input.
    """
    a,b = np.asarray(current,float),np.asarray(reference,float)
    if (a.shape != b.shape or a.ndim == 0 or a.shape[-1] != 5
        or not np.isfinite(a).all() or not np.isfinite(b).all()
        or np.any(a<0) or np.any(b<=0)):
        raise ValueError("invalid or zero reference block trace")
    out = a/b
    if not np.isfinite(out).all():
        raise ValueError("nonfinite ratio")
    return out
