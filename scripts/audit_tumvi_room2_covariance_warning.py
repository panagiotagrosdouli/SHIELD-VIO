"""Apply unchanged room1 exploratory alarms to a second development parent."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
from zipfile import ZipFile
import numpy as np

from scripts.crosscheck_tumvi_room1_pose import checked
from scripts.audit_tumvi_gyro_pose_criteria import load_nominal, load_gyro
from scripts.audit_tumvi_covariance_warning import first_pose_confirmation, compare
from shield_vio.health.prefix_covariance_alarm import alarms, PREFIX_NS, DWELL_NS, THRESHOLD, GAP_NS

REPORT_SHA="b62c53de96f8b1d7b5a630f97691e293fbcdd4c046864b72a2b45c28ee0aa7da"


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ("nominal","low","high","pose-report","output"):
        p.add_argument("--"+n,type=Path,required=True)
    a=p.parse_args()
    checked(a.pose_report,REPORT_SHA)
    with ZipFile(a.pose_report) as z:
        report=json.loads(z.read("gyro_pose_criteria.json"))
    if report["sequence"]!="room2":
        raise ValueError("unexpected physical parent")
    onsets=first_pose_confirmation(report)
    a.output.mkdir(parents=True,exist_ok=False)
    states={"nominal":load_nominal(a.nominal,a.output/"nominal","room2"),
            "gyro_step_low":load_gyro(a.low,a.output/"low","gyro_step_low","room2"),
            "gyro_step_high":load_gyro(a.high,a.output/"high","gyro_step_high","room2")}
    out={}
    for name,rows in states.items():
        t=np.array([s.timestamp_camera_ns for s in rows],dtype=np.int64)
        v=np.array([s.variances for s in rows])
        found=alarms(t,v)
        out[name]={"rows":len(t),"first_observed_pose_confirmation_ns":onsets[name],
                   "post_prefix_elapsed_s":float((t[-1]-t[0]-PREFIX_NS)*1e-9),
                   "methods":{k:compare(s,onsets[name]) for k,s in found.items()}}
    result={"sequence":"room2","physical_parents":1,"prefix_ns":PREFIX_NS,
            "dwell_ns":DWELL_NS,"gap_ns":GAP_NS,"threshold":THRESHOLD,
            "rules_unchanged_from_room1":True,"arms":out,
            "confirmatory":False,"training_authorized":False,"test_partition_loaded":False,
            "claim_boundary":"Additional development parent; not a blind test. Pose-only confirmation, missing nonpose criteria, no calibrated false alarm or efficacy estimate."}
    (a.output/"room2_covariance_warning.json").write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    print(json.dumps(result,indent=2,allow_nan=False))


if __name__=="__main__":
    main()
