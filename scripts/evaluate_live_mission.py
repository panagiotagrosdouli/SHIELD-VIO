"""Exploratory paired mission metrics: independent truth, common guard, no model fitting."""
import argparse
import csv
import json
from pathlib import Path

import numpy as np

from scripts.audit_rtabmap_db import audit as audit_db
from scripts.mission_fault_evidence import fault_evidence, obstacle_evidence


def rows(p):
    with p.open() as f:
        return list(csv.DictReader(f))


def rotation(q):
    x,y,z,w=q
    if not np.isfinite(q).all() or abs(np.linalg.norm(q)-1)>1e-3:
        raise ValueError("invalid pose quaternion")
    return np.array([[1-2*(y*y+z*z),2*(x*y-z*w),2*(x*z+y*w)],
                     [2*(x*y+z*w),1-2*(x*x+z*z),2*(y*z-x*w)],
                     [2*(x*z-y*w),2*(y*z+x*w),1-2*(x*x+y*y)]])


def poses(data, truth=False):
    stamps=[]; positions=[]; rotations=[]
    for row in data:
        t=int(row["timestamp_ns"])
        p=np.array([float(row[k]) for k in ("x","y","z")])
        r=rotation(np.array([float(row[k]) for k in ("qx","qy","qz","qw")]))
        if stamps and t<=stamps[-1]:
            raise ValueError("nonmonotonic poses")
        if not np.isfinite(p).all():
            raise ValueError("nonfinite position")
        stamps.append(t)
        positions.append(p+r@np.array([0.,0.,.12]) if truth else p)
        rotations.append(r)
    return np.asarray(stamps,dtype=np.int64),np.asarray(positions),np.asarray(rotations)


def nearest(t, query, max_ns=100_000_000):
    if not len(t):
        return None
    j=int(np.searchsorted(t,query))
    i=min((max(0,j-1),min(j,len(t)-1)),key=lambda k:abs(int(t[k])-query))
    return i if abs(int(t[i])-query)<=max_ns else None


def evaluate(root, *, frontend="openvins"):
    if frontend not in ("openvins", "stereo"):
        raise ValueError("invalid frontend")
    m=json.loads((root/"mission.json").read_text())
    out={"mission_started":m["mission_started"],"completed_goals":m["completed_goals"],
         "goal_count":m["goal_count"],"mission_complete":m["mission_complete"],
         "confirmatory":False,
         "appearance_seed":int((root/"appearance_seed.txt").read_text())}
    if not m["mission_started"] or "end_ns" not in m:
        # Preserve evidence even when initialization fails; no missing data treated as zero error.
        for name, file in (("fused_odom_evidence","vio_adapter.json"),("slam_evidence","slam/summary.json")):
            if (root/file).is_file():
                out[name]=json.loads((root/file).read_text())
        return out | {"observability":"mission_not_started"}
    start,end=m["start_ns"],m["end_ns"]
    ot,op,orr=poses(rows(root/"slam/odom.csv"))
    tt,tp,tr=poses(rows(root/"evaluation_only/truth.csv"),truth=True)
    if not len(ot) or not len(tt):
        return out | {"observability":"missing_pose"}
    oi,ti=nearest(ot,start),nearest(tt,start)
    if oi is None or ti is None:
        return out | {"observability":"missing_initial_anchor"}
    # One initial orientation and translation alignment, no future-data fit or rescale.
    align=tr[ti]@orr[oi].T
    origin=tp[ti]-align@op[oi]
    series={}
    for row in rows(root/"commands.csv"):
        t=int(row["sim_ns"])
        if start<=t<=end:
            series[t]=row
    times=sorted(series)
    divergence_logged = any("odom_guard_latched" in r for r in series.values())
    divergence_enabled = any(r.get("odom_guard_enabled") == "1" for r in series.values())
    divergence_stamps = [t for t,r in series.items() if r.get("odom_guard_latched") == "1"]
    supported=unsafe=motion=unknown=held=0.
    squared=[]
    for t,next_t in zip(times,times[1:]):
        dt=(next_t-t)/1e9
        if dt>.25:
            unknown+=dt
            continue
        row=series[t]
        moving=abs(float(row["applied_v"]))>.01 or abs(float(row["applied_w"]))>.02
        motion+=dt*moving
        held+=dt*(row["state"] in ("HOLD_RELOCALIZE","RECOVERY_DWELL","HOLD_DIVERGENCE"))
        i,j=nearest(ot,t),nearest(tt,t)
        if i is None or j is None:
            unknown+=dt
            continue
        e=float(np.linalg.norm(align@op[i]+origin-tp[j]))
        squared.append(e*e)
        supported+=dt
        unsafe+=dt*(moving and e>.5)
    fault_rows=rows(root/"faults.csv")
    fault_report=fault_evidence(fault_rows,list(series.values()),start,end)
    obstacle_report=obstacle_evidence(rows(root/"evaluation_only/obstacle.csv"),start,end)
    database=audit_db(root/"map.db")
    vio=json.loads((root/"vio_adapter.json").read_text()) if frontend=="openvins" else {}
    graph=json.loads((root/"slam/summary.json").read_text())
    total=(end-start)/1e9
    return out | {"observability":"observed" if supported else "no_shared_support",
                  "mission_sim_seconds":total,"supported_seconds":supported,
                  "unobserved_seconds":max(0.,total-supported),"motion_command_seconds":motion,
                  "held_seconds":held,"observed_unsafe_motion_seconds":unsafe,
                  "experimental_odom_guard_enabled":divergence_enabled,
                  "odom_divergence_observed":bool(divergence_stamps) if divergence_logged else None,
                  "first_odom_divergence_sim_s":(min(divergence_stamps)-start)/1e9 if divergence_stamps else None,
                  "unsafe_error_threshold_m":.5,"initial_aligned_odom_rmse_m":
                  float(np.sqrt(np.mean(squared))) if squared else None,
                  "faulted_camera_messages":sum(x["applied_fault"]=="camera_blackout" for x in fault_rows),
                  "faulted_imu_messages":sum(x["applied_fault"]=="gyro_bias" for x in fault_rows),
                  "reported_loop_pairs":graph["reported_unique_loop_pairs"],
                  "database_audit":database,"fault_evidence":fault_report,"dynamic_obstacle":obstacle_report,
                  "fused_odom_evidence":vio,
                  "graph_nodes":graph["graph_nodes"],"mapping_observed":graph["mapping_observed"],
                  "truth_is_evaluation_only":True,"risk_is_calibrated_probability":False}


def _shared_observability(*arms):
    return all(x.get("observability") == "observed" and
               x.get("supported_seconds", 0) >= .9 * x.get("mission_sim_seconds", 1)
               for x in arms)


def _artifact_integrity(arm):
    return bool(arm.get("mapping_observed") and
                arm.get("fused_odom_evidence", {}).get("accepted", 0) > 0 and
                arm.get("dynamic_obstacle", {}).get("motion_observed") and
                arm.get("database_audit", {}).get("database_integrity_ok"))


def _fault_delivery_verified(arm):
    return bool(arm.get("faulted_camera_messages", 0) > 0 and
                arm.get("faulted_imu_messages", 0) > 0 and
                arm.get("fault_evidence", {}).get("delivery_verified"))


def compare(cases):
    pairs={}
    for condition in ("clean","fault"):
        a,b=cases.get(condition+"_baseline"),cases.get(condition+"_shield")
        if not a or not b:
            continue
        seed_equal = a.get("appearance_seed") == b.get("appearance_seed")
        shared = bool(seed_equal and _shared_observability(a, b))
        completed = bool(a.get("mission_complete") and b.get("mission_complete"))
        matched = bool(shared and completed)
        pair={"matched_completion_and_observability":matched,
              "shared_observability":shared,
              "completed_goals_baseline":a.get("completed_goals"),
              "completed_goals_shield":b.get("completed_goals"),
              "paired_appearance_seed":a.get("appearance_seed") if seed_equal else None,
              "unsafe_motion_difference_shield_minus_baseline_s":
              (b["observed_unsafe_motion_seconds"]-a["observed_unsafe_motion_seconds"]
               if matched else None)}
        if condition=="fault":
            delivery = bool(shared and _fault_delivery_verified(a) and
                            _fault_delivery_verified(b))
            recovery = bool(delivery and
                            b.get("fault_evidence", {}).get(
                                "camera_hold_and_resume_verified"))
            pair.update({
                # This remains false when the injected fault prevents the
                # unshielded arm from finishing. It is not a matched-completion
                # comparison and must not be used for a superiority claim.
                "matched_completion_and_observability":bool(matched and delivery),
                # Fault experiments have a different primary question: was the
                # fault delivered and did SHIELD hold and resume safely?
                "fault_evidence_and_recovery_verified":recovery,
                "fault_delivery_verified":delivery,
                "baseline_fault_completion_is_diagnostic":True,
                "baseline_degradation_observed":not bool(a.get("mission_complete")),
            })
        pairs[condition]=pair
    return {"cases":cases,"paired_comparison":pairs,"confirmatory":False,
            "note":"One seed per arm; no superiority claim. Commanded motion is not collision measurement."}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",type=Path,required=True)
    a=p.parse_args()
    cases={}
    for condition in ("clean","fault"):
        for mode in ("baseline","shield"):
            name=condition+"_"+mode
            try:
                cases[name]=evaluate(a.root/name)
            except (OSError,ValueError,KeyError) as exc:
                cases[name]={"observability":"evaluation_failed","error":str(exc)}
    report=compare(cases)
    (a.root/"comparison.json").write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(report,indent=2))
    clean_pair = report["paired_comparison"].get("clean", {})
    fault_pair = report["paired_comparison"].get("fault", {})
    required_artifacts = [cases.get(name, {}) for name in
                          ("clean_baseline", "clean_shield",
                           "fault_baseline", "fault_shield")]
    if (not all(_artifact_integrity(x) for x in required_artifacts)
            or not clean_pair.get("matched_completion_and_observability")
            or not fault_pair.get("fault_evidence_and_recovery_verified")
            or not all(cases.get("clean_"+mode, {}).get("database_audit", {}).get(
                "global_loop_observed") for mode in ("baseline", "shield"))):
        raise SystemExit(1)


if __name__=="__main__":
    main()

