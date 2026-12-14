"""Evaluate actually observed faults, obstacle motion, and post-fault command recovery."""
import math


def fault_evidence(faults, commands, start, end):
    selected = [r for r in faults if start <= int(r["stamp_ns"]) <= end]
    blackout = [r for r in selected if r["applied_fault"]=="camera_blackout"]
    bias = [r for r in selected if r["applied_fault"]=="gyro_bias"]
    cam_ok = bool(blackout) and {r["stream"] for r in blackout}=={"left","right"} and all(
        25 <= (int(r["stamp_ns"])-start)/1e9 < 30 and float(r["published_value"])==0
        for r in blackout) and any(float(r["source_value"])>0 for r in blackout)
    bias_ok = bool(bias) and all(55 <= (int(r["stamp_ns"])-start)/1e9 < 65
        and r["stream"]=="imu" and math.isclose(float(r["published_value"])-float(r["source_value"]),.12,abs_tol=1e-8)
        for r in bias)
    during=[r for r in commands if start+26*10**9 <= int(r["sim_ns"]) < start+30*10**9]
    after=[r for r in commands if start+30*10**9 <= int(r["sim_ns"]) < start+55*10**9]
    def moving(r):
        return abs(float(r["applied_v"]))>.01 or abs(float(r["applied_w"]))>.02
    held = bool(during) and any(r["state"]=="HOLD_RELOCALIZE" for r in during) and not any(map(moving,during))
    resumed = [r for r in after if r["state"] in ("RUN","SLOW") and moving(r) and r["sensor_ok"]=="1" and r["map_ok"]=="1"]
    return {"camera_blackout_verified":cam_ok,"gyro_bias_verified":bias_ok,
            "delivery_verified":cam_ok and bias_ok,"camera_hold_verified":held,
            "camera_resume_verified":bool(resumed),"camera_hold_and_resume_verified":held and bool(resumed),
            "camera_recovery_latency_sim_s":(min(int(r["sim_ns"]) for r in resumed)-start)/1e9-30 if resumed else None,
            "recovery_means_resumed_command_not_global_relocalization":True}


def obstacle_evidence(rows,start,end):
    selected=[r for r in rows if start <= int(r["timestamp_ns"]) <= end
              and r["child"].split("::")[-1].split("/")[-1]=="block"]
    points=[(float(r["x"]),float(r["y"]),float(r["z"])) for r in selected]
    if not points or not all(math.isfinite(v) for p in points for v in p):
        return {"motion_observed":False,"samples":len(points),"y_span_m":None}
    span=max(p[1] for p in points)-min(p[1] for p in points)
    return {"motion_observed":span>=.5,"samples":len(points),"y_span_m":span,
            "source":"Gazebo obstacle link poses, evaluation only"}
