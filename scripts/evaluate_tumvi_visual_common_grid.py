"""Common-grid visual-degradation diagnostic with export-precision pairing."""
from __future__ import annotations
import argparse
import io
import json
from pathlib import Path
import numpy as np

from scripts.evaluate_tumvi_blackout_pair import load, series, pairs, START, STOP, FAULT_SHA
from scripts.evaluate_tumvi_room1_openvins import REPLAY_SHA, REFERENCE_SHA, parse_reference
from scripts.crosscheck_tumvi_room1_pose import checked, stats

# Export time uses five decimal places (10 us); clock offset seven (0.1 us).
# Bound two rounded times plus two rounded offsets and float epoch conversion.
TOLERANCE_NS = 12_000
DIM_SHA = "349b585adda48086339d031f6a51f4940ae111ed29fbada80510d13923c8e0a9"
BLUR_SHA = "7fa57e223a3cc4a73f81a44b6de497d18d23e854256552f00e6c9bbcd8f61087"


def common_grid(arms, tolerance_ns):
    """Align each arm to nominal without filling unsupported/missing states."""
    nominal=arms["nominal"][0]
    indices={"nominal":np.arange(len(nominal),dtype=int)}
    details={}
    for name,arm in arms.items():
        if name=="nominal":
            continue
        t=arm[0]
        if min(np.diff(nominal).min(),np.diff(t).min())<=2*tolerance_ns:
            raise ValueError("pair tolerance does not uniquely separate adjacent samples")
        i,j=pairs(nominal,t,tolerance_ns=tolerance_ns)
        lookup=np.full(len(nominal),-1,dtype=int);lookup[i]=j
        indices[name]=lookup
        details[name]={"matched":len(i),"unmatched_nominal":len(nominal)-len(i),
                       "unmatched_fault":len(t)-len(j),
                       "maximum_pair_offset_ns":int(np.max(abs(nominal[i]-t[j]))) if len(i) else None}
    matched=np.logical_and.reduce([i>=0 for i in indices.values()])
    rows=np.flatnonzero(matched)
    # Exclude pairs whose phase labels differ at a boundary.
    def phase(t):
        return np.searchsorted([START,STOP,STOP+5_000_000_000],t,side="right")
    phases=phase(nominal[rows])
    agree=np.logical_and.reduce([phase(arms[name][0][ix[rows]])==phases for name,ix in indices.items()])
    support=np.logical_and.reduce([arms[name][3][ix[rows]] for name,ix in indices.items()])
    out={}
    for k,name in enumerate(("pre_fault","during_fault","post_fault_0_5s","post_fault_later")):
        m=(phases==k)&agree&support
        r=rows[m]
        out[name]={"joint_supported_rows":len(r),"matched_phase_rows":int(((phases==k)&agree).sum()),"arms":{}}
        for method,ix in indices.items():
            t,e,cov,mask,fit=arms[method]
            a=ix[r]
            out[name]["arms"][method]={"position_m":stats(e[a]),
                "covariance_trace_median":float(np.median(cov[a])) if len(a) else None,
                "position_samples_over_1m":int((e[a]>1.).sum())}
    return {"tolerance_ns":tolerance_ns,"nominal_rows":len(nominal),
        "pairing_by_arm":details,"joint_matched_rows":len(rows),
        "phase_boundary_excluded":int((~agree).sum()),"joint_supported_suffix":int((agree&support).sum()),
        "phases":out}


def raw_comparison(states):
    """Compare raw positions in identical pre-fault estimator coordinate frame.

    Unlike reference error, this measures deviation from nominal estimator output.
    No ground-truth alignment or missing-reference exclusion is needed here.
    """
    t={k:np.array([s.timestamp_camera_ns for s in v],dtype=np.int64) for k,v in states.items()}
    pos={k:np.array([s.position for s in v]) for k,v in states.items()}
    cov={k:np.array([s.variances.sum() for s in v]) for k,v in states.items()}
    nominal=t["nominal"]
    pre=nominal<START
    if not pre.any():
        raise ValueError("no pre-fault nominal state support")
    out={}
    for name in states:
        i,j=pairs(nominal,t[name],tolerance_ns=TOLERANCE_NS)
        # This specific archived pilot has complete one-to-one pairing.
        if len(i)!=len(nominal) or len(j)!=len(t[name]):
            raise ValueError("raw comparison requires complete paired export")
        if not np.array_equal(nominal[i]<START,t[name][j]<START):
            raise ValueError("pre-fault phase mismatch")
        if not np.array_equal(pos["nominal"][i[pre[i]]],pos[name][j[pre[i]]]):
            raise ValueError("raw world frame not verified by pre-fault position equality")
        for a,b in zip(i[pre[i]],j[pre[i]],strict=True):
            x,y=states["nominal"][a],states[name][b]
            for key in ("orientation_wxyz","velocity","gyro_bias","accel_bias","variances"):
                if not np.array_equal(getattr(x,key),getattr(y,key)):
                    raise ValueError("pre-fault state differs")
        phases={"pre_fault":nominal<START,"during_fault":(nominal>=START)&(nominal<STOP),
                "post_fault_0_5s":(nominal>=STOP)&(nominal<STOP+5_000_000_000),
                "post_fault_later":nominal>=STOP+5_000_000_000}
        out[name]={}
        for phase,m in phases.items():
            mask=m[i]
            out[name][phase]={"difference_from_nominal_m":stats(np.linalg.norm(pos[name][j[mask]]-pos["nominal"][i[mask]],axis=1)),
                             "covariance_trace_median":float(np.median(cov[name][j[mask]])) if mask.any() else None}
    return {"pre_fault_state_count":int(pre.sum()),"pre_fault_state_components_equal":True,
            "not_ground_truth_error":True,"arms":out}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ("nominal","blackout","dim","blur","reference","output"):
        p.add_argument("--"+n,type=Path,required=True)
    a=p.parse_args()
    raw=checked(a.reference,REFERENCE_SHA)
    rt,rp=parse_reference(raw)
    rq=np.loadtxt(io.BytesIO(raw),delimiter=",",comments="#",usecols=(5,6,7,4))
    a.output.mkdir(parents=True,exist_ok=False)
    arms={}
    raw_states={}
    for name,digest in (("nominal",REPLAY_SHA),("blackout",FAULT_SHA),("dim",DIM_SHA),("blur",BLUR_SHA)):
        states=load(getattr(a,name),digest,a.output/name,name)
        if len(states)!=2688:
            raise ValueError("unexpected archived state count")
        arms[name]=series(states,rt,rp,rq)
        raw_states[name]=states
    result={"sequence":"room1","physical_parents":1,
            "state_counts":{k:len(v[0]) for k,v in arms.items()},
            "raw_estimate_comparison":raw_comparison(raw_states),
            "strict_5us_sensitivity":common_grid(arms,5_000),
            "export_precision_12us":common_grid(arms,TOLERANCE_NS),
            "confirmatory":False,"test_partition_loaded":False,"failure_labels_generated":False,
            "claim_boundary":"Joint reference and camera support; position-only diagnostics, no recovery or predictor efficacy claim."}
    (a.output/"visual_common_grid.json").write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    print(json.dumps(result,indent=2,allow_nan=False))


if __name__=="__main__":
    main()
