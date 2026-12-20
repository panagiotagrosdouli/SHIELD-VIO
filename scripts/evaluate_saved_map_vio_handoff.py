"""Stationary, read-only fresh VIO epoch alignment to an independently localized map.

No ground truth enters the handoff transform; it is used only to score later
poses. This is not a continuous-odom TF handoff or a motion authorization.
"""
import argparse
import json
import math
from pathlib import Path
from scripts.evaluate_saved_map_relocalization import evaluate, nearest, planar, rows, wrap


def alignment(source, target):
    """SE(2) transform taking poses in source frame to target frame."""
    sx,sy,sa=source
    tx,ty,ta=target
    a=wrap(ta-sa)
    c,s=math.cos(a),math.sin(a)
    return tx-c*sx+s*sy,ty-s*sx-c*sy,a


def apply(transform, pose):
    tx,ty,a=transform
    x,y,yaw=pose
    c,s=math.cos(a),math.sin(a)
    return tx+c*x-s*y,ty+s*x+c*y,wrap(a+yaw)


def error(a,b):
    return math.hypot(a[0]-b[0],a[1]-b[1]),abs(math.degrees(wrap(a[2]-b[2])))


def evaluate_handoff(graph,mapping_truth,events,map_poses,prior,fresh,trial_truth):
    out={"passed":False,"confirmatory":False,"motion_authorized":False,
         "alignment_uses_truth":False,"frontend":"actual_corrected_openvins"}
    if not evaluate(graph,mapping_truth,events,map_poses,trial_truth)["passed"]:
        return out | {"reason":"saved-map localization gate failed"}
    for label,seq in (("prior",prior),("fresh",fresh)):
        stamps=[int(r["timestamp_ns"]) for r in seq]
        if (len(stamps)<20 or stamps[-1]-stamps[0]<1_000_000_000
                or any(b<=a for a,b in zip(stamps,stamps[1:]))
                or any(r["frame_id"]!="global" for r in seq)):
            return out | {"reason":f"insufficient valid {label} OpenVINS epoch"}
    first=int(fresh[0]["timestamp_ns"])
    prior_end=int(prior[-1]["timestamp_ns"])
    out.update(prior_samples=len(prior),fresh_samples=len(fresh),
               prior_last_sim_s=prior_end/1e9,fresh_first_sim_s=first/1e9)
    if first<=prior_end:
        return out | {"reason":"fresh epoch overlaps prior epoch"}
    if not any(int(e["timestamp_ns"])<first and int(e["loop_closure_id"])>0 for e in events):
        return out | {"reason":"no pre-restart visual localization event"}
    pairs=[]
    for row in map_poses:
        t=int(row["timestamp_ns"])
        if t<first or row["frame_id"]!="map":
            continue
        v=nearest(fresh,t)
        if v is not None:
            pairs.append((t,planar(row),planar(v)))
    if not pairs:
        return out | {"reason":"no synchronized fresh map/VIO anchor"}
    anchor_t,mp,vp=pairs[0]
    map_from_vio=alignment(vp,mp)
    out.update(anchor_sim_s=anchor_t/1e9,map_from_fresh_vio=list(map_from_vio))
    # Fix map gauge from MAPPING data. Never use trial truth to form map_from_vio.
    g=min((r for r in graph if r["timestamp_ns"]),key=lambda r:int(r["timestamp_ns"]))
    ref=nearest(mapping_truth,int(g["timestamp_ns"]))
    if ref is None:
        return out | {"reason":"no independent mapping anchor"}
    world_from_map=alignment(planar(g),planar(ref,truth=True))
    checks=[]
    for t,mp,vp in pairs[1:]:
        if t<anchor_t+1_000_000_000:
            continue
        truth=nearest(trial_truth,t)
        if truth is None:
            continue
        aligned=apply(map_from_vio,vp)
        checks.append((t,*error(aligned,mp),
                       *error(apply(world_from_map,aligned),planar(truth,truth=True))))
    support=sorted(set(r[0] for r in checks))
    out["independent_post_anchor_samples"]=len(support)
    if checks:
        out.update(max_map_disagreement_m=max(x[1] for x in checks),
                   max_map_yaw_disagreement_deg=max(x[2] for x in checks),
                   max_truth_position_error_m=max(x[3] for x in checks),
                   max_truth_yaw_error_deg=max(x[4] for x in checks))
    out["passed"]=(len(support)>=3 and support[-1]-support[0]>=1_000_000_000
                   and all(x[1]<=.15 and x[2]<=10 and x[3]<=.5 and x[4]<=20 for x in checks))
    if not out["passed"]:
        out["reason"]="insufficient or inconsistent independent post-anchor samples"
    return out


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source",type=Path,required=True)
    p.add_argument("--trial",type=Path,required=True)
    a=p.parse_args()
    try:
        # Process receipts establish separate launches; raw timestamps alone do not prove a restart.
        receipt=json.loads((a.trial/"epoch_processes.json").read_text())
        if (receipt["prior_pid"]==receipt["fresh_pid"] or not receipt["prior_group_stopped"]
                or receipt["motion_authorized"]):
            raise ValueError("invalid or missing process isolation evidence")
        report=evaluate_handoff(rows(a.source/"slam/optimized_graph.csv"),
            rows(a.source/"evaluation_only/truth.csv"),rows(a.trial/"events.csv"),
            rows(a.trial/"poses.csv"),rows(a.trial/"prior_vio.csv"),
            rows(a.trial/"fresh_vio.csv"),rows(a.trial/"evaluation_only/truth.csv"))
        report["process_receipt"]=receipt
    except (OSError,ValueError,KeyError) as exc:
        report={"passed":False,"confirmatory":False,"motion_authorized":False,"reason":str(exc)}
    (a.trial/"handoff_report.json").write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(report,indent=2))
    if not report["passed"]:
        raise SystemExit(1)


if __name__=="__main__":
    main()
