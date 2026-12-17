"""Evaluate the two archived room1 inertial stresses without composite labels."""
from __future__ import annotations

import argparse
import io
import json
from pathlib import Path
from zipfile import ZipFile

import numpy as np

from scripts.audit_tumvi_visual_pose_criteria import NAMES, pose_observations, summarize_criterion
from scripts.crosscheck_tumvi_room1_pose import checked, stats
from scripts.evaluate_tumvi_blackout_pair import load, pairs, START, STOP
from scripts.evaluate_tumvi_room1_openvins import REPLAY_SHA, REFERENCE_SHA, SOURCE_SHA, parse_reference
from scripts.evaluate_tumvi_visual_common_grid import TOLERANCE_NS
from shield_vio.evaluation.failure_definition import load_failure_definition
from shield_vio.experiments.openvins_adapter import _parse_states

PINS = {
    "gyro_step_low": ("b4d2c84d6627bac7d3663467de71bfefa08c3513a92420d98f486f650e14b69f", .05),
    "gyro_step_high": ("28dea938f098b2b1f9e508da3eb40c0ed2466ddf8fe934e1663169c468bb894c", .20),
}
IMU_SHA = "e36f08b02b9cdd897e220661ed97e500aa5dd75e2195d17144dced4e62f06698"


def validate_receipt(bag, replay, fault, name):
    _, magnitude = PINS[name]
    if (bag["sequence"] != "room1" or bag["source"]["archive_sha256"] != SOURCE_SHA
        or replay["sequence"] != "room1" or fault["sequence"] != "room1"
        or replay["condition"] != name or fault["condition"] != name
        or fault["start_ns"] != START or fault["end_ns_exclusive"] != STOP
        or fault["gyro_z_step_rad_s"] != magnitude or fault["changed_imu_samples"] != 1594
        or fault["input_imu_sha256"] != IMU_SHA
        or fault["source_bag_sha256"] != bag["bag_sha256"]
        or fault["maximum_delta_error_rad_s"] > 1e-12
        or replay["state_rows"] != 2688
        or any(d["test_partition_loaded"] is not False for d in (bag,replay,fault))
        or any(d["ground_truth_in_bag"] is not False for d in (bag,fault))
        or any(fault[k] is not True for k in ("camera_payloads_unchanged","accelerometer_unchanged",
               "timestamps_unchanged","outside_episode_imu_unchanged","output_readback_verified"))):
        raise ValueError("unexpected gyro replay receipt")


def load_gyro(path, folder, name):
    checked(path,PINS[name][0])
    folder.mkdir()
    with ZipFile(path) as z:
        bag,replay,fault=(json.loads(z.read(n+"_receipt.json")) for n in ("bag","replay","fault"))
        validate_receipt(bag,replay,fault,name)
        for n in ("state_estimate.txt","state_deviation.txt"):
            (folder/n).write_bytes(z.read("raw/"+n))
    states=_parse_states(folder/"state_estimate.txt",folder/"state_deviation.txt")
    if len(states)!=2688:
        raise ValueError("unexpected state count")
    return states


def paired_raw(nominal, fault):
    a,b=(np.array([s.timestamp_camera_ns for s in arm],dtype=np.int64) for arm in (nominal,fault))
    i,j=pairs(a,b,tolerance_ns=TOLERANCE_NS)
    if len(i)!=len(a) or len(j)!=len(b):
        raise ValueError("incomplete raw pairing")
    pre=a[i]<START
    if not np.array_equal(pre,b[j]<START):
        raise ValueError("pre-fault phase mismatch")
    for x,y in zip(i[pre],j[pre],strict=True):
        for k in ("position","orientation_wxyz","velocity","gyro_bias","accel_bias","variances"):
            if not np.array_equal(getattr(nominal[x],k),getattr(fault[y],k)):
                raise ValueError("pre-fault state mismatch")
    pa=np.array([nominal[x].position for x in i]);pb=np.array([fault[y].position for y in j])
    qa=np.array([nominal[x].orientation_wxyz for x in i]);qb=np.array([fault[y].orientation_wxyz for y in j])
    ang=np.degrees(2*np.arccos(np.clip(abs(np.sum(qa*qb,axis=1)),0,1)))
    pos=np.linalg.norm(pb-pa,axis=1)
    phases={"during":(a[i]>=START)&(a[i]<STOP),
            "post_5s":(a[i]>=STOP)&(a[i]<STOP+5_000_000_000),
            "later":a[i]>=STOP+5_000_000_000}
    return {"matched_rows":len(i),"pre_fault_equal_rows":int(pre.sum()),
            "max_pair_offset_ns":int(max(abs(a[i]-b[j]))),
            "not_ground_truth_error":True,
            "phases":{k:{"position_difference_m":stats(pos[m]),"orientation_difference_deg":stats(ang[m])} for k,m in phases.items()}}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ("nominal","low","high","reference","output"):
        p.add_argument("--"+n,type=Path,required=True)
    a=p.parse_args()
    definition=load_failure_definition("configs/paper/failure_primary_v3.yaml")
    criteria={c.name:c for c in definition.criteria}
    if definition.schema_version!="SHIELD_VIO_FAILURE_V3" or definition.alignment_prefix_seconds!=15.0:
        raise ValueError("unexpected definition")
    if any(criteria[k].comparison!="greater_than" or not criteria[k].requires_ground_truth for k in NAMES):
        raise ValueError("unexpected pose criterion")
    raw=checked(a.reference,REFERENCE_SHA)
    rt,rp=parse_reference(raw)
    rq=np.loadtxt(io.BytesIO(raw),delimiter=",",comments="#",usecols=(5,6,7,4))
    a.output.mkdir(parents=True,exist_ok=False)
    nominal=load(a.nominal,REPLAY_SHA,a.output/"nominal","nominal")
    states={"nominal":nominal,"gyro_step_low":load_gyro(a.low,a.output/"low","gyro_step_low"),
            "gyro_step_high":load_gyro(a.high,a.output/"high","gyro_step_high")}
    arms={}
    for name,rows in states.items():
        t,vals,seg,fit=pose_observations(rows,rt,rp,rq)
        result={k:summarize_criterion(t,vals[k],seg,criteria[k].threshold,criteria[k].persistence_seconds) for k in NAMES}
        for v in result.values():
            v["first_confirmed_seconds_from_injection_start"]=(None if not v["confirmed_exceedance_spans"] else
                (v["confirmed_exceedance_spans"][0]["confirmed_onset_ns"]-START)*1e-9)
        arms[name]={"suffix_rows":len(t),"alignment_fit_rows":fit,"criteria":result,
                    "raw_comparison":paired_raw(nominal,rows)}
    report={"sequence":"room1","physical_parents":1,"definition_version":definition.schema_version,
            "pose_criteria_only":True,"not_assessed_criteria":[c.name for c in definition.criteria if c.name not in NAMES],
            "composite_failure_labels_generated":False,"training_authorized":False,"confirmatory":False,
            "test_partition_loaded":False,"claim_boundary":"Observed criterion spans; no composite events or predictor lead time. Injection time used only for offline reporting.",
            "arms":arms}
    (a.output/"gyro_pose_criteria.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    print(json.dumps(report,indent=2,allow_nan=False))


if __name__=="__main__":
    main()
