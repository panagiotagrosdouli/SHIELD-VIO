"""Fixed native MSCKF diagnostic alarms on three archived room1 runs."""
from __future__ import annotations

import argparse
import hashlib
import io
import json
from pathlib import Path
from zipfile import ZipFile

import numpy as np

from scripts.crosscheck_tumvi_room1_pose import checked
from scripts.audit_tumvi_covariance_warning import first_pose_confirmation, compare

PINS={
    "nominal":"d62d535453262ff83ac8aaa1e8a8c42e85e004cc94cf632ebc54b5a30b28b7d2",
    "gyro_step_low":"88bdf0a97fba184c42e155f4d37b9530a9caa78a2528cdeaf5630c74c73e3e39",
    "gyro_step_high":"2509d1d132b79dc6649e442967dc83f89256db5522a087ea8540029abf873bf3",
}
REPORT_SHA="d676009b2bf72502e22373ec263e92bc75bcb8e7ea9739406909dd715da21ec5"
FIELDS=("openvins.msckf_gate_rejection_fraction","openvins.msckf_gated_count",
        "openvins.msckf_ekf_update_executed")
PREFIX_NS=15_000_000_000
GAP_NS=75_000_000


def episodes(t,condition,dwell):
    t=np.asarray(t,dtype=np.int64)
    condition=np.asarray(condition,dtype=bool)
    if t.ndim!=1 or len(t)<2 or condition.shape!=t.shape or np.any(np.diff(t)<=0):
        raise ValueError("invalid event grid")
    starts=[]
    start=None
    active=False
    for i,yes in enumerate(condition):
        if t[i]-t[0]<=PREFIX_NS or not yes or (i>0 and t[i]-t[i-1]>GAP_NS):
            start=None
            active=False
            continue
        if start is None:
            start=i
        if not active and t[i]-t[start]>=dwell:
            starts.append(int(t[i]))
            active=True
    return starts


def evaluate(t,values,valid):
    x=np.asarray(values,float)
    ok=np.asarray(valid,bool)
    if x.shape!=(len(t),3) or ok.shape!=x.shape or not np.isfinite(x[ok]).all():
        raise ValueError("invalid native feature rows")
    if np.any((x[ok[:,0],0]<0)|(x[ok[:,0],0]>1)) or np.any(x[ok[:,1],1]<0) or not np.isin(x[ok[:,2],2],[0.,1.]).all():
        raise ValueError("native feature outside range")
    reject=ok[:,0]&ok[:,1]&(x[:,0]>=.5)&(x[:,1]>=3)
    no_update=ok[:,2]&(x[:,2]==0)
    return {"majority_rejection":episodes(t,reject,250_000_000),
            "msckf_no_update":episodes(t,no_update,500_000_000)}


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def load(path,name):
    checked(path,PINS[name])
    with ZipFile(path) as z:
        prefix="telemetry/"
        manifest=z.read(prefix+"sidecar/sidecar_manifest.json")
        csv=z.read(prefix+"sidecar/openvins_telemetry_features.csv")
        audit=z.read(prefix+"audit/telemetry_audit.json")
        m=json.loads(manifest)
        a=json.loads(audit)
        if (m["sequence"]!="room1" or m["rows"]!=2688 or not m["prefix_invariance"]
            or m["feature_csv_sha256"]!=digest(csv) or m["source_audit_sha256"]!=digest(audit)
            or not a["baseline_export_exact_match"] or m["training_authorized"] or m["test_partition_loaded"]):
            raise ValueError("sidecar provenance mismatch")
        for f in ("state_estimate.txt","state_deviation.txt"):
            raw=z.read(prefix+"baseline/clean/raw/"+f)
            if raw!=z.read(prefix+"instrumented/clean/raw/"+f):
                raise ValueError("state exports differ")
        if name!="nominal":
            identity=json.loads(z.read(prefix+"condition_identity.json"))
            if (identity["condition"]!=name or identity["exact_archived_state_match"] is not True
                or identity["sidecar_manifest_sha256"]!=digest(manifest)
                or identity["sidecar_csv_sha256"]!=digest(csv)):
                raise ValueError("condition binding mismatch")
    # Read integer timestamps without float conversion; missing values never
    # satisfy any diagnostic. Event-clock age only, not wall-clock availability.
    import csv as csv_module
    rows=list(csv_module.DictReader(io.StringIO(csv.decode())))
    if len(rows)!=2688:
        raise ValueError("unexpected row count")
    t=np.array([int(r["timestamp_ns"]) for r in rows],dtype=np.int64)
    x=np.array([[float(r[k]) for k in FIELDS] for r in rows])
    missing=np.array([[int(r[k+"__missing"]) for k in FIELDS] for r in rows])
    if not np.isin(missing,[0,1]).all():
        raise ValueError("invalid missing flag")
    ok=missing==0
    sources=np.array([[int(r[k+"__source_timestamp_ns"]) for k in FIELDS] for r in rows],dtype=np.int64)
    age=t[:,None]-sources
    if np.any((age[ok]<1_000_000)|(age[ok]>100_000_000)):
        raise ValueError("native feature timestamp outside causal support")
    return t,x,ok


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ("nominal","low","high","pose-report","output"):
        p.add_argument("--"+n,type=Path,required=True)
    a=p.parse_args()
    checked(a.pose_report,REPORT_SHA)
    with ZipFile(a.pose_report) as z:
        onsets=first_pose_confirmation(json.loads(z.read("gyro_pose_criteria.json")))
    out={}
    for name,path in (("nominal",a.nominal),("gyro_step_low",a.low),("gyro_step_high",a.high)):
        t,x,ok=load(path,name)
        found=evaluate(t,x,ok)
        out[name]={"rows":len(t),"first_observed_pose_confirmation_ns":onsets[name],
                   "methods":{k:compare(v,onsets[name]) for k,v in found.items()}}
    result={"sequence":"room1","physical_parents":1,"arms":out,
            "rules":{"majority_rejection":{"fraction_min":.5,"gated_count_min":3,"dwell_s":.25},
                     "msckf_no_update":{"dwell_s":.5}},
            "confirmatory":False,"training_authorized":False,"test_partition_loaded":False,
            "claim_boundary":"Exploratory fixed diagnostic rules; MSCKF update absence is not full visual starvation, motion gate not assessed. Missingness is unknown. No reference or injection schedule enters rules; not calibrated risk or composite labels."}
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    print(json.dumps(result,indent=2,allow_nan=False))


if __name__=="__main__":
    main()
