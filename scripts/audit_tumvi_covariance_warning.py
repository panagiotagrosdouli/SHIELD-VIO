"""Six room1 runs: frozen prefix-based alarms versus observed pose criterion onset."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
from zipfile import ZipFile
import numpy as np

from scripts.crosscheck_tumvi_room1_pose import checked
from scripts.evaluate_tumvi_room1_openvins import REPLAY_SHA
from scripts.evaluate_tumvi_blackout_pair import load, FAULT_SHA
from scripts.evaluate_tumvi_visual_common_grid import DIM_SHA, BLUR_SHA
from scripts.audit_tumvi_gyro_pose_criteria import load_gyro
from shield_vio.health.prefix_covariance_alarm import alarms, PREFIX_NS, DWELL_NS, THRESHOLD, GAP_NS

VISUAL_REPORT_SHA="ed83c4c4f8c13366cce12f39e1a94108fc97c7a6fed53631d56db8c7d7055cbc"
GYRO_REPORT_SHA="d676009b2bf72502e22373ec263e92bc75bcb8e7ea9739406909dd715da21ec5"


def first_pose_confirmation(report):
    if report["definition_version"]!="SHIELD_VIO_FAILURE_V3" or report["pose_criteria_only"] is not True or report["composite_failure_labels_generated"] is not False:
        raise ValueError("unexpected label boundary")
    return {name:min((span["confirmed_onset_ns"] for c in arm["criteria"].values()
                     for span in c["confirmed_exceedance_spans"]),default=None)
            for name,arm in report["arms"].items()}


def compare(starts,onset):
    # No observed pose event is not a verified negative composite label.
    return {"alarm_count":len(starts),"alarm_timestamps_ns":starts,
            "first_alarm_lead_s":None if onset is None or not starts else (onset-starts[0])*1e-9,
            "alarms_before_observed_onset":None if onset is None else sum(t<onset for t in starts),
            "first_alarm_at_least_half_second_early":None if onset is None else bool(starts and onset-starts[0]>=500_000_000)}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ("nominal","blackout","dim","blur","low","high","visual-report","gyro-report","output"):
        p.add_argument("--"+n,type=Path,required=True)
    a=p.parse_args()
    checked(a.visual_report,VISUAL_REPORT_SHA);checked(a.gyro_report,GYRO_REPORT_SHA)
    with ZipFile(a.visual_report) as z:
        visual=first_pose_confirmation(json.loads(z.read("pose_criteria.json")))
    with ZipFile(a.gyro_report) as z:
        gyro=first_pose_confirmation(json.loads(z.read("gyro_pose_criteria.json")))
    if visual["nominal"]!=gyro["nominal"]:
        raise ValueError("nominal label reports disagree")
    onsets={**visual,**gyro}
    a.output.mkdir(parents=True,exist_ok=False)
    states={n:load(getattr(a,n),d,a.output/n,n) for n,d in
            (("nominal",REPLAY_SHA),("blackout",FAULT_SHA),("dim",DIM_SHA),("blur",BLUR_SHA))}
    states.update(gyro_step_low=load_gyro(a.low,a.output/"low","gyro_step_low"),
                  gyro_step_high=load_gyro(a.high,a.output/"high","gyro_step_high"))
    out={}
    for n,rows in states.items():
        t=np.array([s.timestamp_camera_ns for s in rows],dtype=np.int64)
        if len(t)!=2688:
            raise ValueError("unexpected source state count")
        v=np.array([s.variances for s in rows])
        # Only these two arrays enter alarm construction.
        found=alarms(t,v)
        onset=onsets[n]
        out[n]={"rows":len(t),"first_observed_pose_confirmation_ns":onset,
                "post_prefix_elapsed_s":float((t[-1]-t[0]-PREFIX_NS)*1e-9),
                "methods":{k:compare(s,onset) for k,s in found.items()}}
    result={"sequence":"room1","physical_parents":1,"prefix_ns":PREFIX_NS,
            "dwell_ns":DWELL_NS,"gap_ns":GAP_NS,"threshold":THRESHOLD,
            "confirmatory":False,"training_authorized":False,"test_partition_loaded":False,
            "threshold_selection_authorized":False,
            "claim_boundary":"Post-hoc fixed engineering rule on viewed development runs. Pose-only confirmation, not composite event labels or validated false-alarm rates. Assumes healthy initial prefix. No injection metadata, reference or paired nominal features used by alarm.",
            "arms":out}
    (a.output/"covariance_warning.json").write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    print(json.dumps(result,indent=2,allow_nan=False))


if __name__=="__main__":
    main()
