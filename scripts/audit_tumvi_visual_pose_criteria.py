"""Offline pose-only criterion audit, not a composite failure label generator."""
from __future__ import annotations

import argparse
import io
import json
from pathlib import Path
import numpy as np

from scripts.crosscheck_tumvi_room1_pose import checked, interpolate, fit_rotation, stats, PREFIX, DELTA, TOL, STATE_GAP
from scripts.evaluate_tumvi_room1_openvins import REPLAY_SHA, REFERENCE_SHA, parse_reference
from scripts.evaluate_tumvi_blackout_pair import load, FAULT_SHA
from scripts.evaluate_tumvi_visual_common_grid import DIM_SHA, BLUR_SHA
from shield_vio.evaluation.failure_definition import load_failure_definition
from shield_vio.evaluation.prediction_targets import build_persistent_failure_events

NAMES=("position_error_m","orientation_error_deg","translation_rpe_1s_m","rotation_rpe_1s_deg")


def summarize_criterion(t, values, segments, threshold, persistence):
    """Report only confirmed exceedance spans within continuous observed segments.

    Never bridge unknown samples or a discontinuity in reference/estimator
    support. A span touching an unknown boundary may be censored.
    """
    t=np.asarray(t,dtype=np.int64)
    x=np.asarray(values,float)
    seg=np.asarray(segments)
    if t.ndim!=1 or len(t)<2 or x.shape!=t.shape or seg.shape!=t.shape or np.any(np.diff(t)<=0):
        raise ValueError("invalid observable grid")
    if not np.isfinite(threshold) or threshold<=0 or not np.isfinite(persistence) or persistence<0:
        raise ValueError("invalid criterion limits")
    observed=np.isfinite(x)&(seg>=0)
    cuts=np.r_[0,np.flatnonzero((~observed[1:])|(~observed[:-1])|(seg[1:]!=seg[:-1])|(np.diff(t)>STATE_GAP))+1,len(t)]
    spans=[]
    for a,b in zip(cuts[:-1],cuts[1:]):
        if not observed[a] or b-a<2:
            continue
        ev=build_persistent_failure_events(t[a:b],x[a:b]>threshold,persistence_seconds=persistence)
        for onset,end in zip(ev.onsets_ns,ev.offsets_ns,strict=True):
            spans.append({"confirmed_onset_ns":int(onset),"last_confirmed_ns":int(end),
                          "end_censored_by_support_boundary":bool(end==t[b-1])})
    return {"threshold":threshold,"persistence_s":persistence,"observed_rows":int(observed.sum()),
            "unsupported_rows":int((~observed).sum()),"observed_error":stats(x[observed]),
            "threshold_exceeding_rows":int((observed&(x>threshold)).sum()),
            "confirmed_exceedance_spans":spans,"span_count":len(spans)}


def pose_observations(states,rt,rp,rq):
    from scipy.spatial.transform import Rotation
    t=np.array([round(s.timestamp_imu_s*1e9) for s in states],dtype=np.int64)
    camera=np.array([s.timestamp_camera_ns for s in states],dtype=np.int64)
    ep=np.array([s.position for s in states])
    eq=np.array([s.orientation_wxyz[[1,2,3,0]] for s in states])
    er=Rotation.from_quat(eq).as_matrix()
    p,r,ids,upper=interpolate(rt,rp,rq,t)
    cutoff=int(t[0])+PREFIX
    good=ids>=0
    fit=good&(t<=cutoff)&(upper<=cutoff)
    suffix=t>cutoff
    valid=good&suffix
    rot,trans=fit_rotation(ep,p,fit)
    vals={k:np.full(len(t),np.nan) for k in NAMES}
    vals[NAMES[0]][valid]=np.linalg.norm(rot.apply(ep[valid])+trans-p[valid],axis=1)
    vals[NAMES[1]][valid]=np.degrees(Rotation.from_matrix(np.swapaxes(r[valid],1,2)@(rot.as_matrix()@er[valid])).magnitude())
    # Composite segment IDs prevent persistence crossing a hidden GT gap even
    # when valid samples on both sides are adjacent on the estimator grid.
    ss=np.cumsum(np.r_[False,np.diff(t)>STATE_GAP])
    segment=np.cumsum(np.r_[True,(np.diff(ids)!=0)|(np.diff(ss)!=0)])
    segment=np.where(valid,segment,-1)
    for j in np.flatnonzero(valid):
        target=int(t[j])-DELTA
        k=int(np.searchsorted(t,target))
        i=min((max(0,k-1),min(k,len(t)-1)),key=lambda a:abs(int(t[a])-target))
        if i>=j or not valid[i] or abs(int(t[i])-target)>TOL or segment[i]!=segment[j]:
            continue
        vals[NAMES[2]][j]=np.linalg.norm(r[i].T@(p[j]-p[i])-er[i].T@(ep[j]-ep[i]))
        vals[NAMES[3]][j]=np.degrees(Rotation.from_matrix((r[i].T@r[j]).T@(er[i].T@er[j])).magnitude())
    return camera[suffix],{k:v[suffix] for k,v in vals.items()},segment[suffix],int(fit.sum())


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ("nominal","blackout","dim","blur","reference","output"):
        p.add_argument("--"+n,type=Path,required=True)
    a=p.parse_args()
    definition=load_failure_definition("configs/paper/failure_primary_v3.yaml")
    criteria={c.name:c for c in definition.criteria}
    if definition.schema_version!="SHIELD_VIO_FAILURE_V3" or definition.alignment_prefix_seconds!=15.0:
        raise ValueError("unexpected failure definition")
    if any(criteria[k].comparison!="greater_than" or not criteria[k].requires_ground_truth for k in NAMES):
        raise ValueError("unexpected pose criterion definition")
    raw=checked(a.reference,REFERENCE_SHA)
    rt,rp=parse_reference(raw)
    rq=np.loadtxt(io.BytesIO(raw),delimiter=",",comments="#",usecols=(5,6,7,4))
    a.output.mkdir(parents=True,exist_ok=False)
    arms={}
    for name,digest in (("nominal",REPLAY_SHA),("blackout",FAULT_SHA),("dim",DIM_SHA),("blur",BLUR_SHA)):
        states=load(getattr(a,name),digest,a.output/name,name)
        t,vals,seg,fit=pose_observations(states,rt,rp,rq)
        arms[name]={"suffix_rows":len(t),"alignment_fit_rows":fit,
                    "criteria":{k:summarize_criterion(t,vals[k],seg,criteria[k].threshold,criteria[k].persistence_seconds) for k in NAMES}}
    report={"sequence":"room1","physical_parents":1,"definition_version":definition.schema_version,
            "pose_criteria_only":True,"not_assessed_criteria":[c.name for c in definition.criteria if c.name not in NAMES],
            "composite_failure_labels_generated":False,"training_authorized":False,
            "confirmatory":False,"test_partition_loaded":False,
            "claim_boundary":"Criterion-specific observed spans, not merged composite events, recovery or negative labels.",
            "arms":arms}
    (a.output/"pose_criteria.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    print(json.dumps(report,indent=2,allow_nan=False))


if __name__=="__main__":
    main()
