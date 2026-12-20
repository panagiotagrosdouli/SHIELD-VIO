"""Evaluate a new, stationary saved-map localization session with independent truth.

The mapping-phase first graph node fixes the map gauge. No trial truth is used
for localization or alignment. A new accepted visual loop to a known map node,
fresh map-frame poses and independently measured accuracy are all required.
"""
import argparse
import bisect
import csv
import json
import math
from pathlib import Path


def rows(path):
    with path.open() as f:
        return list(csv.DictReader(f))


def wrap(angle):
    return math.atan2(math.sin(angle), math.cos(angle))


def planar(row, truth=False):
    x, y = float(row["x"]), float(row["y"])
    qx, qy, qz, qw = (float(row[k]) for k in ("qx", "qy", "qz", "qw"))
    if not all(math.isfinite(v) for v in (x,y,qx,qy,qz,qw)) or abs(
            math.sqrt(qx*qx+qy*qy+qz*qz+qw*qw)-1) > .001:
        raise ValueError("invalid pose")
    yaw = math.atan2(2*(qw*qz+qx*qy),1-2*(qy*qy+qz*qz))
    if truth:  # Model origin -> calibrated IMU origin, as in live mission evaluator.
        x += .24*(qx*qz+qy*qw)
        y += .24*(qy*qz-qx*qw)
    return x,y,yaw


def nearest(data, t, max_ns=100_000_000):
    stamps = [int(r["timestamp_ns"]) for r in data]
    if not stamps:
        return None
    if any(b <= a for a,b in zip(stamps,stamps[1:])):
        raise ValueError("nonmonotonic truth timestamps")
    i = bisect.bisect_left(stamps,t)
    j = min((max(0,i-1),min(i,len(stamps)-1)),key=lambda k:abs(stamps[k]-t))
    return data[j] if abs(stamps[j]-t) <= max_ns else None


def evaluate(graph, mapping_truth, events, estimates, trial_truth):
    out = {"confirmatory":False,"truth_evaluation_only":True,"motion_authorized":False,
           "position_tolerance_m":.5,"yaw_tolerance_deg":20.,
           "required_pose_samples":3,"passed":False}
    known = {int(r["node_id"]) for r in graph if int(r["node_id"])>0}
    candidates = sorted((r for r in graph if r["timestamp_ns"]),key=lambda r:int(r["timestamp_ns"]))
    if not candidates or not trial_truth:
        return out | {"reason":"missing mapping anchor or trial truth"}
    anchor = candidates[0]
    ref = nearest(mapping_truth,int(anchor["timestamp_ns"]))
    if ref is None:
        return out | {"reason":"no independent mapping anchor"}
    mx,my,ma = planar(anchor)
    tx,ty,ta = planar(ref,truth=True)
    angle = wrap(ta-ma)
    c,s = math.cos(angle),math.sin(angle)
    out["mapping_anchor_node"] = int(anchor["node_id"])
    valid_events = sorted({int(r["timestamp_ns"]) for r in events
                           if int(r["loop_closure_id"]) in known
                           and int(r["loop_closure_id"]) != int(r["ref_id"])})
    out["known_map_visual_loop_events"] = len(valid_events)
    base = planar(trial_truth[0],truth=True)
    displacement = max(math.hypot(p[0]-base[0],p[1]-base[1])
                       for p in (planar(r,truth=True) for r in trial_truth))
    out["max_trial_displacement_m"] = displacement
    if not valid_events:
        return out | {"reason":"no observed visual loop to saved graph"}
    first = valid_events[0]
    out["first_visual_loop_sim_s"] = first/1e9
    errors = []
    for row in estimates:
        t = int(row["timestamp_ns"])
        if not first <= t <= first+5_000_000_000 or row["frame_id"] != "map":
            continue
        truth = nearest(trial_truth,t)
        if truth is None:
            continue
        x,y,yaw = planar(row)
        gx,gy,ga = planar(truth,truth=True)
        wx,wy = tx+c*(x-mx)-s*(y-my),ty+s*(x-mx)+c*(y-my)
        errors.append((t,math.hypot(wx-gx,wy-gy),abs(math.degrees(wrap(yaw+angle-ga)))))
    out["associated_pose_samples"] = len(errors)
    if errors:
        out["max_position_error_m"] = max(e[1] for e in errors)
        out["max_yaw_error_deg"] = max(e[2] for e in errors)
    # Distinct timestamps; a repeated callback cannot count as new evidence.
    support = sorted(set(e[0] for e in errors))
    out["passed"] = (len(support)>=3 and support[-1]-support[0]>=1_000_000_000
                     and all(e[1]<=.5 and e[2]<=20. for e in errors)
                     and displacement<=.1)
    if not out["passed"]:
        out["reason"] = "insufficient or inaccurate localization support, or trial moved"
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source",type=Path,required=True)
    p.add_argument("--trial",type=Path,required=True)
    a = p.parse_args()
    try:
        report = evaluate(rows(a.source/"slam/optimized_graph.csv"),
                          rows(a.source/"evaluation_only/truth.csv"),
                          rows(a.trial/"events.csv"), rows(a.trial/"poses.csv"),
                          rows(a.trial/"evaluation_only/truth.csv"))
    except (OSError,ValueError,KeyError) as exc:
        report = {"passed":False,"confirmatory":False,"reason":str(exc)}
    (a.trial/"localization_report.json").write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(report,indent=2))
    if not report["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
