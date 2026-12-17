"""Exploratory evaluation-only common-window diagnostics on archived live missions."""
import argparse
import json
from pathlib import Path

import numpy as np

from scripts.evaluate_live_mission import nearest, poses, rows

ARMS = ("clean_baseline", "clean_shield", "fault_baseline", "fault_shield")


def summarize(intervals, window_s):
    # Intervals: start, end, position error, vertical error, moving, heuristic.
    support = moving = unsafe = low_score_unsafe = sum_sq = sum_z_sq = 0.
    for begin, end, err, zerr, motion, score in intervals:
        if end - begin > .25 or end <= begin or not np.isfinite(err):
            continue
        dt = max(0., min(end, window_s) - max(begin, 0.))
        support += dt
        moving += dt * motion
        unsafe += dt * (motion and err > .5)
        low_score_unsafe += dt * (motion and err > .5 and np.isfinite(score) and score < .4)
        sum_sq += dt * err**2
        sum_z_sq += dt * zerr**2
    return {"window_s": window_s, "supported_s": support,
            "unsupported_s": max(0., window_s-support),
            "moving_s": moving, "unsafe_command_s": unsafe,
            "unsafe_command_low_score_s": low_score_unsafe,
            "time_weighted_rmse_m": float(np.sqrt(sum_sq/support)) if support else None,
            "time_weighted_vertical_rmse_m": float(np.sqrt(sum_z_sq/support)) if support else None}


def audit_arm(root, window_s):
    m = json.loads((root / "mission.json").read_text())
    start, end = m["start_ns"], m["end_ns"]
    if not m["mission_started"] or end-start < window_s*1e9:
        raise ValueError("mission does not support requested elapsed window")
    ot, op, orr = poses(rows(root/"slam/odom.csv"))
    tt, tp, tr = poses(rows(root/"evaluation_only/truth.csv"), truth=True)
    oi, ti = nearest(ot, start), nearest(tt, start)
    if oi is None or ti is None:
        raise ValueError("missing initial pose anchor")
    align = tr[ti] @ orr[oi].T
    origin = tp[ti]-align@op[oi]
    series = {int(r["sim_ns"]): r for r in rows(root/"commands.csv")
              if start <= int(r["sim_ns"]) <= end}
    times = sorted(series)
    intervals = []
    first = None
    for t, nxt in zip(times, times[1:]):
        elapsed = (t-start)/1e9
        if elapsed >= window_s:
            break
        i,j = nearest(ot,t), nearest(tt,t)
        if i is None or j is None:
            continue
        delta = align@op[i]+origin-tp[j]
        err = float(np.linalg.norm(delta))
        if first is None and err > .5:
            first = elapsed
        row = series[t]
        motion = abs(float(row["applied_v"])) > .01 or abs(float(row["applied_w"])) > .02
        intervals.append((elapsed, (nxt-start)/1e9, err, abs(float(delta[2])),
                          motion, float(row["heuristic_score"])))
    return summarize(intervals, window_s) | {"first_sample_error_over_half_m_s":first,
                                            "completed_goals_full_mission":m["completed_goals"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = {"confirmatory":False, "truth_evaluation_only":True,
              "post_hoc":True, "claim_boundary":"One seed, unequal completion, common elapsed windows not matched tasks; no causal treatment effect.",
              "windows":{str(w):{arm:audit_arm(args.root/arm,w) for arm in ARMS} for w in (30.,54.)}}
    args.output.write_text(json.dumps(result, indent=2, allow_nan=False)+"\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
