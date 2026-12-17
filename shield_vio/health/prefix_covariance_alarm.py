"""Fixed exploratory causal covariance alarm, not a calibrated probability."""
from __future__ import annotations
import numpy as np
from shield_vio.health.covariance_blocks import covariance_block_traces

PREFIX_NS=15_000_000_000
DWELL_NS=250_000_000
GAP_NS=75_000_000
THRESHOLD=6.
LOG_SCALE_FLOOR=.1


def alarms(t, variances):
    """Own-run prefix only; no nominal control, fault schedule or reference.

    All scores start after the fixed prefix. Each score is a one-sided robust
    log-variance deviation; the mixed sum is a legacy empirical comparator.
    Gaps break alarm dwell. No probabilistic interpretation.
    """
    t=np.asarray(t)
    blocks=covariance_block_traces(variances)
    if t.ndim!=1 or t.dtype.kind not in "iu" or len(t)<2 or np.any(np.diff(t)<=0) or blocks.shape!=(len(t),5):
        raise ValueError("invalid state grid")
    if np.any(blocks<=0):
        raise ValueError("zero block cannot be logged")
    x=np.log(np.column_stack([blocks.sum(axis=1),blocks]))
    prefix=t-t[0]<=PREFIX_NS
    if prefix.sum()<2 or prefix.all() or np.any(np.diff(t[prefix])>GAP_NS) or t[prefix][-1]-t[0]<PREFIX_NS-GAP_NS:
        raise ValueError("incomplete initialization prefix")
    center=np.median(x[prefix],axis=0)
    scale=np.maximum(1.4826*np.median(abs(x[prefix]-center),axis=0),LOG_SCALE_FLOOR)
    z=(x-center)/scale
    scores={"mixed":z[:,0],"velocity":z[:,3],"max_block":z[:,1:].max(axis=1)}
    result={}
    for name,s in scores.items():
        starts=[];start=None;active=False
        for i in range(len(t)):
            if prefix[i] or s[i]<THRESHOLD or (i>0 and t[i]-t[i-1]>GAP_NS):
                start=None;active=False
                continue
            if start is None:
                start=i
            if not active and t[i]-t[start]>=DWELL_NS:
                starts.append(int(t[i]));active=True
        result[name]=starts
    return result
