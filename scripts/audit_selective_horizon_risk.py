"""Exploratory selective-forecast diagnostics; abstention is not a safety action."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from scripts.audit_horizon_coherence import load_validation, SOURCE_SHA, HORIZONS

LIMITS = (.1,.25,.5,1.)
INDEX = 2


def disagreement_acceptance(p,q,limit):
    """Fixed label-free gate using all contemporaneous original Platt horizons."""
    p,q=np.asarray(p,float),np.asarray(q,float)
    if p.ndim!=2 or p.shape!=q.shape or p.shape[1]!=len(HORIZONS):
        raise ValueError("incompatible forecast vectors")
    if not np.isfinite(p).all() or not np.isfinite(q).all() or np.any((p<0)|(p>1)|(q<0)|(q>1)):
        raise ValueError("invalid probability")
    if not np.isfinite(limit) or not 0<=limit<=1:
        raise ValueError("invalid disagreement limit")
    return np.max(np.abs(p-q),axis=1)<=limit


def summarize(p,q,y,parents):
    p,q,y,parents=np.asarray(p,float),np.asarray(q,float),np.asarray(y),np.asarray(parents)
    disagreement_acceptance(p,q,1.)
    if y.shape!=p.shape or y.dtype!=np.bool_ or parents.shape!=(len(y),) or not len(y):
        raise ValueError("invalid label or parent identity")
    yy=y[:,INDEX]
    if not yy.any():
        raise ValueError("positive coverage undefined")
    def metrics(mask):
        if not mask.any():
            return {"rows":0,"positives":0,"prevalence":None,"LOG_mean_probability":None,
                    "GBT_mean_probability":None,"LOG_brier":None,"GBT_brier":None}
        return {"rows":int(mask.sum()),"positives":int(yy[mask].sum()),
                "prevalence":float(yy[mask].mean()),
                "LOG_mean_probability":float(p[mask,INDEX].mean()),
                "GBT_mean_probability":float(q[mask,INDEX].mean()),
                "LOG_brier":float(np.mean((p[mask,INDEX]-yy[mask])**2)),
                "GBT_brier":float(np.mean((q[mask,INDEX]-yy[mask])**2))}
    selected={}
    for limit in LIMITS:
        m=disagreement_acceptance(p,q,limit)
        selected[str(limit)]={"accepted":metrics(m),"abstained":metrics(~m),
             "coverage":float(m.mean()),"positive_coverage":float(yy[m].sum()/yy.sum())}
    return {"source_sha256":SOURCE_SHA,"evaluation_horizon_s":2.,"common_rows":len(y),
            "physical_parents":len(np.unique(parents)),
            "by_parent":{str(s):metrics(parents==s) for s in np.unique(parents)},
            "fixed_disagreement_limits":selected,"confirmatory":False,
            "threshold_selected":False,"training_authorized":False,"test_partition_loaded":False,
            "claim_boundary":"Post-hoc common-row diagnostic; not event recall, risk guarantee or deployed abstention."}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    a=parser.parse_args()
    y,parents,p=load_validation(a.source)
    result=summarize(p["LOG-PLATT"],p["GBT-PLATT"],y,parents)
    a.output.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    print(json.dumps(result,indent=2,allow_nan=False))


if __name__=="__main__":
    main()
