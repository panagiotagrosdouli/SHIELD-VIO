"""Evaluate live simulator outcomes from independent model-pose observations."""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import numpy as np

CASES = ("clean_shield","blackout_bypass","blackout_shield")


def read(path):
    with path.open() as stream:
        return list(csv.DictReader(stream))


def evaluate(root):
    receipt = json.loads((root/"receipt.json").read_text())
    if not receipt["finished"] or not receipt["armed_once"] or receipt["hardware"] or receipt["ground_truth_control"]:
        raise ValueError("invalid live execution receipt")
    origin = receipt["source_origin_ns"]
    pose = read(root/"evaluation_only_model_pose.csv")
    t = np.array([int(x["timestamp_ns"])-origin for x in pose])
    p = np.array([[float(x[k]) for k in ("px","py","pz")] for x in pose])
    if len(t)<100 or np.any(np.diff(t)<=0) or not np.isfinite(p).all() or t[0]>100_000_000 or t[-1]<11_700_000_000:
        raise ValueError("insufficient independent truth coverage")
    def at(sec):
        return np.array([np.interp(sec*1e9,t,p[:,i]) for i in range(3)])
    trace = read(root/"control.csv")
    h = read(root/"health.csv")
    before = [x for x in h if 2_000_000_000 <= int(x["elapsed_ns"]) < 4_000_000_000]
    during = [x for x in h if 4_000_000_000 <= int(x["elapsed_ns"]) < 7_000_000_000]
    if len(before)<10 or len(during)<20:
        raise ValueError("insufficient live sensor support")
    fault = receipt["case"] != "clean_shield"
    if fault and any(float(x["visual_quality"]) != 0 or float(x["risk_proxy"]) != 1 for x in during):
        raise ValueError("blackout was not reflected in actual sensor proxy")
    if min(float(x["visual_quality"]) for x in before)<.35:
        raise ValueError("unhealthy pre-fault scene")
    movement = float(np.linalg.norm(at(3.9)-at(2.0)))
    total = float(np.linalg.norm(at(11.7)-at(.1)))
    post_stop = float(np.linalg.norm(at(11.7)-at(5.0)))
    applied_during = [float(x["applied_v"]) for x in trace if 4_500_000_000 <= int(x["elapsed_ns"]) < 7_000_000_000]
    if not applied_during:
        raise ValueError("no applied command support")
    if receipt["case"] == "blackout_shield":
        checks = {"moved_before_fault": movement>.10,
                  "no_motion_command_during_fault": max(map(abs,applied_during))<1e-6,
                  "independent_pose_stays_stopped": post_stop<.06,
                  "mission_aborted": total<.55}
    else:
        checks = {"moved_before_fault": movement>.10,
                  "goal_reached_by_truth": .75<=total<=1.05,
                  "continued_during_fault_window": float(np.median(applied_during))>.05}
    return {"receipt":receipt,"health_rows":len(h),"control_rows":len(trace),"truth_rows":len(t),
            "pre_fault_motion_m":movement,"final_displacement_m":total,"post_5s_displacement_m":post_stop,
            "median_applied_v_during_window":float(np.median(applied_during)),"checks":checks,"passed":all(checks.values())}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",type=Path,required=True)
    a=p.parse_args()
    result={"schema":"SHIELD_VIO_LIVE_ROS2_GAZEBO_V1","cases":{},
            "hardware":False,"predictor_evaluated":False,"estimator_evaluated":False,"confirmatory":False}
    for case in CASES:
        try:
            result["cases"][case]=evaluate(a.root/case)
        except (ValueError,FileNotFoundError,KeyError) as exc:
            result["cases"][case]={"passed":False,"blocker":str(exc)}
    result["passed"]=all(x["passed"] for x in result["cases"].values())
    (a.root/"summary.json").write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    print(json.dumps(result,indent=2))
    if not result["passed"]:
        raise ValueError("one or more live simulator checks failed")


if __name__=="__main__":
    main()
