"""Causal independent camera/gyro relative rotation consistency."""
from __future__ import annotations

import cv2
import numpy as np

MAX_IMU_GAP_NS=15_000_000


def gyro_camera_rotation(t, omega, start, end, r_ci):
    """Previous-camera coordinates to current-camera coordinates.

    Integrate body angular rate using zero-order hold with samples at or
    before each integration interval. No future samples, bias estimate or
    estimator state. Missing IMU support returns None.
    """
    t=np.asarray(t)
    w=np.asarray(omega,float)
    r=np.asarray(r_ci,float)
    if (t.ndim!=1 or t.dtype.kind not in "iu" or len(t)<2 or np.any(np.diff(t)<=0)
        or w.shape!=(len(t),3) or not np.isfinite(w).all() or end<=start
        or r.shape!=(3,3) or not np.isfinite(r).all()
        or not np.allclose(r.T@r,np.eye(3),atol=1e-6) or not np.isclose(np.linalg.det(r),1.,atol=1e-6)):
        raise ValueError("invalid rotation or IMU grid")
    i=int(np.searchsorted(t,start,side="right"))-1
    j=int(np.searchsorted(t,end,side="right"))-1
    if i<0 or j<i or start-int(t[i])>MAX_IMU_GAP_NS or end-int(t[j])>MAX_IMU_GAP_NS:
        return None
    if np.any(np.diff(t[i:j+1])>MAX_IMU_GAP_NS):
        return None
    d=np.eye(3)
    for k in range(i,j+1):
        a=max(int(t[k]),start)
        b=min(int(t[k+1]),end) if k<j else end
        if b>a:
            d=d@cv2.Rodrigues(w[k]*((b-a)*1e-9))[0]
    return r@d.T@r.T


def rotation_disagreement_rad_s(visual,gyro,duration_s):
    if not np.isfinite(duration_s) or duration_s<=0:
        raise ValueError("invalid duration")
    rotations=[np.asarray(x,float) for x in (visual,gyro)]
    if any(x.shape!=(3,3) or not np.isfinite(x).all()
           or not np.allclose(x.T@x,np.eye(3),atol=1e-6)
           or not np.isclose(np.linalg.det(x),1.,atol=1e-6) for x in rotations):
        raise ValueError("invalid rotation")
    e=rotations[0]@rotations[1].T
    return float(np.arccos(np.clip((np.trace(e)-1.)/2.,-1.,1.))/duration_s)
