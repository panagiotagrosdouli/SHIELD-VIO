"""Independent SciPy-based retrospective and prefix pose diagnostics for room1."""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
from pathlib import Path
from zipfile import ZipFile

import numpy as np

from scripts.evaluate_tumvi_room1_openvins import REPLAY_SHA, REFERENCE_SHA, HEADER

GAP = 25_000_000
STATE_GAP = 75_000_000
PREFIX = 15_000_000_000
DELTA = 1_000_000_000
TOL = 25_000_000
REPORT_SHA = "ab1d727d216e503e71426b75e6b98e657df5da6eb0317cf87b58498bf0d7e372"


def checked(path, expected):
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != expected:
        raise ValueError("unexpected source hash")
    return raw


def stamps(t):
    t = np.asarray(t)
    if t.ndim != 1 or t.dtype.kind not in "iu" or len(t)<2 or np.any(t<0) or np.any(t[1:]<=t[:-1]):
        raise ValueError("invalid timestamps")
    return t.astype(np.int64)


def interpolate(rt, rp, rq, t):
    from scipy.spatial.transform import Rotation, Slerp
    rt,t = stamps(rt),stamps(t)
    rp,rq = np.asarray(rp,float),np.asarray(rq,float)
    if rp.shape!=(len(rt),3) or rq.shape!=(len(rt),4) or not np.isfinite(rp).all() or not np.isfinite(rq).all() or np.any(abs(np.linalg.norm(rq,axis=1)-1)>1e-3):
        raise ValueError("invalid reference poses")
    cuts = np.r_[0,np.flatnonzero(np.diff(rt)>GAP)+1,len(rt)]
    p = np.full((len(t),3),np.nan)
    r = np.full((len(t),3,3),np.nan)
    ids = np.full(len(t),-1,dtype=int)
    upper = np.full(len(t),-1,dtype=np.int64)
    for k,(a,b) in enumerate(zip(cuts,cuts[1:])):
        mask = (t>=rt[a]) & (t<=rt[b-1])
        if not mask.any():
            continue
        ids[mask]=k
        upper[mask]=rt[np.searchsorted(rt,t[mask])]
        if b-a==1:
            p[mask]=rp[a]
            r[mask]=Rotation.from_quat(rq[a]).as_matrix()
            continue
        x=(rt[a:b]-rt[a])*1e-9
        q=(t[mask]-rt[a])*1e-9
        p[mask]=np.column_stack([np.interp(q,x,rp[a:b,j]) for j in range(3)])
        r[mask]=Slerp(x,Rotation.from_quat(rq[a:b]))(q).as_matrix()
    return p,r,ids,upper


def fit_rotation(e,p,mask):
    from scipy.spatial.transform import Rotation
    x,y=e[mask],p[mask]
    if len(x)<3 or min(np.linalg.matrix_rank(x-x.mean(axis=0)),np.linalg.matrix_rank(y-y.mean(axis=0)))<2:
        raise ValueError("degenerate alignment geometry")
    rot,_=Rotation.align_vectors(y-y.mean(axis=0),x-x.mean(axis=0))
    return rot, y.mean(axis=0)-rot.apply(x.mean(axis=0))


def stats(e):
    e=np.asarray(e,float)
    if not len(e):
        return {"count":0,"rmse":None,"median":None,"max":None}
    return {"count":len(e),"rmse":float(np.sqrt(np.mean(e**2))),"median":float(np.median(e)),"max":float(e.max())}


def pose_diagnostics(t,ep,eq,rt,rp,rq,*,prefix=PREFIX):
    from scipy.spatial.transform import Rotation
    t=stamps(t);ep=np.asarray(ep,float);eq=np.asarray(eq,float)
    if ep.shape!=(len(t),3) or eq.shape!=(len(t),4) or not np.isfinite(ep).all() or not np.isfinite(eq).all() or np.any(abs(np.linalg.norm(eq,axis=1)-1)>1e-3):
        raise ValueError("invalid estimator poses")
    er=Rotation.from_quat(eq).as_matrix()
    p,r,ids,upper=interpolate(rt,rp,rq,t)
    good=ids>=0
    rot,trans=fit_rotation(ep,p,good)
    global_error=stats(np.linalg.norm(rot.apply(ep[good])+trans-p[good],axis=1))
    cutoff=int(t[0])+prefix
    fit=good & (t<=cutoff) & (upper<=cutoff)
    suffix=good & (t>cutoff)
    rot,trans=fit_rotation(ep,p,fit)
    pos=stats(np.linalg.norm(rot.apply(ep[suffix])+trans-p[suffix],axis=1))
    rr=rot.as_matrix()@er[suffix]
    ang=stats(np.degrees(Rotation.from_matrix(np.swapaxes(r[suffix],1,2)@rr).magnitude()))
    # Relative SE3 error E = inv(inv(Tref_i) Tref_j) inv(Test_i) Test_j.
    # Require both states strictly after the fit and continuous state/reference support.
    state_segments=np.cumsum(np.r_[False,np.diff(t)>STATE_GAP])
    te,re=[],[]
    for j in np.flatnonzero(suffix):
        target=int(t[j])-DELTA
        k=int(np.searchsorted(t,target))
        i=min((max(0,k-1),min(k,len(t)-1)),key=lambda a:abs(int(t[a])-target))
        if i>=j or not suffix[i] or abs(int(t[i])-target)>TOL or ids[i]!=ids[j] or state_segments[i]!=state_segments[j]:
            continue
        ref_dp=r[i].T@(p[j]-p[i]);est_dp=er[i].T@(ep[j]-ep[i])
        ref_dr=r[i].T@r[j];est_dr=er[i].T@er[j]
        te.append(np.linalg.norm(ref_dp-est_dp))
        re.append(np.degrees(Rotation.from_matrix(ref_dr.T@est_dr).magnitude()))
    return {"global_position_m":global_error,"prefix_fit_count":int(fit.sum()),
            "suffix_position_m":pos,"suffix_orientation_deg":ang,
            "relative_translation_1s_m":stats(te),"relative_rotation_1s_deg":stats(re),
            "suffix_total_states":int((t>cutoff).sum()),"reference_gap_ns":GAP,
            "state_gap_ns":STATE_GAP,"relative_pair_tolerance_ns":TOL,
            "confirmatory":False,"failure_labels_generated":False,"test_partition_loaded":False}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("replay","reference","previous-report","output"):
        parser.add_argument("--"+name,type=Path,required=True)
    a=parser.parse_args()
    checked(a.replay,REPLAY_SHA)
    raw=checked(a.reference,REFERENCE_SHA)
    checked(a.previous_report,REPORT_SHA)
    reader=csv.reader(io.StringIO(raw.decode("ascii")))
    if tuple(x.strip() for x in next(reader))!=HEADER:
        raise ValueError("reference schema mismatch")
    rows=list(reader)
    rt=np.array([int(x[0]) for x in rows],dtype=np.int64)
    rp=np.array([[float(y) for y in x[1:]] for x in rows])
    with ZipFile(a.replay) as z:
        state=np.loadtxt(io.BytesIO(z.read("raw/state_estimate.txt")))
    with ZipFile(a.previous_report) as z:
        previous=json.loads(z.read("position_evaluation.json"))
    if len(state)!=2688 or len(rt)!=16541:
        raise ValueError("unexpected archived row counts")
    t=np.rint(state[:,0]*1e9).astype(np.int64)
    out=pose_diagnostics(t,state[:,5:8],state[:,1:5],rt,rp[:,:3],rp[:,[4,5,6,3]])
    expected=previous["prefix_position_diagnostic"]
    for observed,prior in [(out["global_position_m"]["rmse"],previous["ate_rmse_m"]),
                           (out["suffix_position_m"]["rmse"],expected["suffix_position_rmse_m"])]:
        if not np.isclose(observed,prior,rtol=0,atol=1e-8):
            raise ValueError("independent RMSE crosscheck failed")
    if (out["global_position_m"]["count"]!=previous["associated_rows"] or
        out["suffix_position_m"]["count"]!=expected["suffix_supported_rows"] or
        out["prefix_fit_count"]!=expected["fit_rows"]):
        raise ValueError("independent support counts disagree")
    out.update(independent_position_crosscheck_passed=True,sequence="room1",
               claim_boundary="Nominal retrospective/prefix diagnostics only; not failure labels.")
    a.output.write_text(json.dumps(out,indent=2,allow_nan=False)+"\n")
    print(json.dumps(out,indent=2,allow_nan=False))


if __name__=="__main__":
    main()
