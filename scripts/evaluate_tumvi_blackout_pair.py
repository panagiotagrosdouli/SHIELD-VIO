"""Matched room1 nominal/blackout diagnostic; no predictor input or safety claim."""
from __future__ import annotations
import argparse
import io
import json
from pathlib import Path
from zipfile import ZipFile

import numpy as np

from scripts.crosscheck_tumvi_room1_pose import checked, interpolate, fit_rotation, stats
from scripts.evaluate_tumvi_room1_openvins import REPLAY_SHA, REFERENCE_SHA, SOURCE_SHA, parse_reference
from shield_vio.experiments.openvins_adapter import _parse_states

FAULT_SHA = "8fdc977404ca749769b253634c2a83570cc2e14a5d1a275f3fc29077c84366c7"
ORIGIN = 1520530308199447626
START = ORIGIN + 40_000_000_000
STOP = ORIGIN + 48_000_000_000
PAIR_TOL = 5_000


def pairs(a,b,*,tolerance_ns=PAIR_TOL):
    if type(tolerance_ns) is not int or tolerance_ns<0:
        raise ValueError("invalid timestamp tolerance")
    a,b=np.asarray(a,dtype=np.int64),np.asarray(b,dtype=np.int64)
    if a.ndim!=1 or b.ndim!=1 or not len(a) or not len(b) or np.any(np.diff(a)<=0) or np.any(np.diff(b)<=0):
        raise ValueError("invalid camera grids")
    j=np.searchsorted(b,a)
    r=np.minimum(j,len(b)-1);l=np.maximum(j-1,0)
    k=np.where(abs(b[l]-a)<=abs(b[r]-a),l,r)
    i=np.flatnonzero(abs(b[k]-a)<=tolerance_ns)
    if len(np.unique(k[i]))!=len(i):
        raise ValueError("ambiguous timestamp pairing")
    return i,k[i]


def load(path,digest,folder,condition):
    if condition not in {"nominal","blackout","dim","blur"}:
        raise ValueError("unregistered replay condition")
    checked(path,digest)
    folder.mkdir()
    with ZipFile(path) as z:
        bag=json.loads(z.read("bag_receipt.json"))
        replay=json.loads(z.read("replay_receipt.json"))
        if bag["sequence"]!="room1" or bag["source"]["archive_sha256"]!=SOURCE_SHA or bag["ground_truth_in_bag"] is not False or replay["test_partition_loaded"] is not False:
            raise ValueError("invalid replay provenance")
        if condition!="nominal":
            f=json.loads(z.read("fault_receipt.json"))
            if (f["condition"]!=condition or replay["condition"]!=condition or f["start_ns"]!=START or f["end_ns_exclusive"]!=STOP or
                f["imu_unchanged"] is not True or f["output_readback_verified"] is not True or
                f["outside_episode_camera_messages_copied"] is not True or
                list(f["changed_frames"].values())!=[160,160] or f["source_bag_sha256"]!=bag["bag_sha256"]):
                raise ValueError("fault receipt mismatch")
        for name in ("state_estimate.txt","state_deviation.txt"):
            (folder/name).write_bytes(z.read("raw/"+name))
    states=_parse_states(folder/"state_estimate.txt",folder/"state_deviation.txt")
    if len(states)!=replay["state_rows"]:
        raise ValueError("state count mismatch")
    return states


def series(states,rt,rp,rq):
    t=np.array([round(s.timestamp_imu_s*1e9) for s in states],dtype=np.int64)
    camera=np.array([s.timestamp_camera_ns for s in states],dtype=np.int64)
    ep=np.array([s.position for s in states])
    p,_,ids,upper=interpolate(rt,rp,rq,t)
    cutoff=int(t[0])+15_000_000_000
    fit=(ids>=0)&(t<=cutoff)&(upper<=cutoff)
    if np.any(camera[fit]>=START):
        raise ValueError("alignment overlaps fault")
    rot,trans=fit_rotation(ep,p,fit)
    error=np.linalg.norm(rot.apply(ep)+trans-p,axis=1)
    cov=np.array([s.variances.sum() for s in states])
    return camera,error,cov,(ids>=0)&(t>cutoff),int(fit.sum())


def compare(clean,fault):
    ct,ce,cv,cm,cf=clean
    ft,fe,fv,fm,ff=fault
    i,j=pairs(ct,ft)
    valid=cm[i]&fm[j]
    elapsed=ct[i]
    phases={"pre_fault":elapsed<START,"during_fault":(elapsed>=START)&(elapsed<STOP),
            "post_fault_0_5s":(elapsed>=STOP)&(elapsed<STOP+5_000_000_000),
            "post_fault_later":elapsed>=STOP+5_000_000_000}
    out={}
    for name,phase in phases.items():
        m=phase&valid
        a,b=i[m],j[m]
        out[name]={"paired_reference_supported":len(a),"paired_grid_rows":int(phase.sum()),
            "nominal_position_m":stats(ce[a]),"blackout_position_m":stats(fe[b]),
            "nominal_covariance_trace_median":float(np.median(cv[a])) if len(a) else None,
            "blackout_covariance_trace_median":float(np.median(fv[b])) if len(b) else None,
            "nominal_samples_over_1m":int((ce[a]>1.).sum()),"blackout_samples_over_1m":int((fe[b]>1.).sum())}
    return {"nominal_states":len(ct),"blackout_states":len(ft),"matched_camera_states":len(i),
            "joint_supported_suffix":int(valid.sum()),"fit_counts":[cf,ff],"phases":out,
            "confirmatory":False,"test_partition_loaded":False,"failure_labels_generated":False,
            "claim_boundary":"One development parent; per-arm pre-fault rigid fit, matched camera times, position-only diagnostics. Output and low error alone do not prove verified recovery."}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ("nominal","blackout","reference","output"):
        p.add_argument("--"+n,type=Path,required=True)
    a=p.parse_args()
    raw=checked(a.reference,REFERENCE_SHA)
    rt,rp=parse_reference(raw)
    rq=np.loadtxt(io.BytesIO(raw),delimiter=",",comments="#",usecols=(5,6,7,4))
    a.output.mkdir(parents=True,exist_ok=False)
    clean=load(a.nominal,REPLAY_SHA,a.output/"nominal","nominal")
    fault=load(a.blackout,FAULT_SHA,a.output/"blackout","blackout")
    result=compare(series(clean,rt,rp,rq),series(fault,rt,rp,rq))
    (a.output/"blackout_comparison.json").write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    print(json.dumps(result,indent=2,allow_nan=False))


if __name__=="__main__":
    main()
