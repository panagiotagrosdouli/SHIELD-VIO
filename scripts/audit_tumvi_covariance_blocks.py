"""Archived matched-control covariance block comparison; not a predictor."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import numpy as np

from scripts.evaluate_tumvi_blackout_pair import load, pairs, START, STOP, FAULT_SHA
from scripts.evaluate_tumvi_room1_openvins import REPLAY_SHA
from scripts.evaluate_tumvi_visual_common_grid import DIM_SHA, BLUR_SHA, TOLERANCE_NS
from shield_vio.health.covariance_blocks import BLOCK_NAMES, covariance_block_traces, relative_block_traces


def audit(states):
    t={k:np.array([s.timestamp_camera_ns for s in v],dtype=np.int64) for k,v in states.items()}
    blocks={k:covariance_block_traces(np.array([s.variances for s in v])) for k,v in states.items()}
    nominal=t["nominal"]
    phases={"pre_fault":(nominal>=START-15_000_000_000)&(nominal<START),
            "during_fault":(nominal>=START)&(nominal<STOP),
            "post_fault_0_5s":(nominal>=STOP)&(nominal<STOP+5_000_000_000),
            "post_fault_later":nominal>=STOP+5_000_000_000}
    out={}
    for name in states:
        i,j=pairs(nominal,t[name],tolerance_ns=TOLERANCE_NS)
        if len(i)!=len(nominal) or len(j)!=len(t[name]):
            raise ValueError("complete matched exports required for this archive")
        ref=blocks["nominal"][i]
        cur=blocks[name][j]
        if not np.array_equal(ref[nominal[i]<START],cur[nominal[i]<START]):
            raise ValueError("pre-fault covariance differs")
        ratios=relative_block_traces(cur,ref)
        mixed=cur.sum(axis=1)/ref.sum(axis=1)
        out[name]={}
        for phase,m in phases.items():
            mask=m[i]
            if not mask.any():
                raise ValueError("empty phase")
            out[name][phase]={"rows":int(mask.sum()),
                "median_same_time_block_ratios":dict(zip(BLOCK_NAMES,np.median(ratios[mask],axis=0).tolist(),strict=True)),
                "legacy_mixed_numeric_sum_ratio":float(np.median(mixed[mask]))}
    base=np.median(blocks["nominal"][phases["pre_fault"]],axis=0)
    return {"sequence":"room1","physical_parents":1,"block_order":list(BLOCK_NAMES),
            "pre_fault_block_medians":dict(zip(BLOCK_NAMES,base.tolist(),strict=True)),
            "legacy_mixed_sum_numeric_shares":dict(zip(BLOCK_NAMES,(base/base.sum()).tolist(),strict=True)),
            "arms":out,"matched_control_is_offline_only":True,
            "confirmatory":False,"training_authorized":False,"test_partition_loaded":False,
            "claim_boundary":"Covariance response to delivered stress, not prediction, failure detection, calibration or integrity bound."}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ("nominal","blackout","dim","blur","output"):
        p.add_argument("--"+n,type=Path,required=True)
    a=p.parse_args()
    a.output.mkdir(parents=True,exist_ok=False)
    states={}
    for n,d in (("nominal",REPLAY_SHA),("blackout",FAULT_SHA),("dim",DIM_SHA),("blur",BLUR_SHA)):
        states[n]=load(getattr(a,n),d,a.output/n,n)
        if len(states[n])!=2688:
            raise ValueError("unexpected state count")
    result=audit(states)
    (a.output/"covariance_blocks.json").write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    print(json.dumps(result,indent=2,allow_nan=False))


if __name__=="__main__":
    main()
