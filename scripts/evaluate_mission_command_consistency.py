"""Offline diagnostic: integrate actual supervisor output and compare local VIO motion.

Command integration is a kinematic reference, not measured wheel motion.
Gazebo truth is used only to score the archived diagnostic, never to fit it.
"""
import argparse
import bisect
import csv
import json
import math
from pathlib import Path
from statistics import median

from scripts.evaluate_saved_map_relocalization import planar, rows
from scripts.evaluate_saved_map_vio_handoff import error
from shield_vio.ros2.recovery_contract import compose, inverse

SECOND = 1_000_000_000
MAX_GAP = 100_000_000


def commands_from_rows(data):
    commands = {}
    last = -1
    for row in data:
        t = int(row['sim_ns'])
        v, w = float(row['applied_v']), float(row['applied_w'])
        if t < last or not math.isfinite(v) or not math.isfinite(w):
            raise ValueError('invalid command trace')
        # Last published sample at a repeated simulation timestamp holds forward.
        commands[t] = (v, w)
        last = t
    return list(commands.items())


def advance(v, w, dt):
    a = w * dt
    if abs(w) < 1e-9:
        return v * dt, 0., a
    return v * math.sin(a) / w, v * (1.-math.cos(a)) / w, a


def integrate(commands, start, stop, stamps=None):
    if start >= stop:
        raise ValueError('invalid integration interval')
    if stamps is None:
        stamps = [t for t, _ in commands]
    i = bisect.bisect_right(stamps, start)-1
    if i < 0:
        return None
    pose = (0., 0., 0.)
    cursor = start
    while cursor < stop:
        t, (v, w) = commands[i]
        end = min(stop, stamps[i+1] if i+1 < len(stamps) else stop)
        if end-t > MAX_GAP:
            return None
        pose = compose(pose, advance(v, w, (end-cursor)/SECOND))
        cursor = end
        i += 1
    return pose


def local_delta(a, b, truth=False):
    return compose(inverse(planar(a,truth=truth)),planar(b,truth=truth))


def timestamp_index(data):
    stamps=[int(r['timestamp_ns']) for r in data]
    if any(b<=a for a,b in zip(stamps,stamps[1:])):
        raise ValueError('nonmonotonic pose evidence')
    return stamps


def associated(data, stamps, t, tolerance=MAX_GAP):
    i=bisect.bisect_left(stamps,t)
    j=min((max(0,i-1),min(i,len(stamps)-1)),key=lambda k:abs(stamps[k]-t))
    return data[j] if abs(stamps[j]-t)<=tolerance else None



def evaluate(odom, ground, commands, start, stop):
    if start >= stop or not odom or not ground or not commands:
        raise ValueError('missing mission evidence')
    stamps = timestamp_index(odom)
    truth_stamps = timestamp_index(ground)
    command_stamps = [t for t,_ in commands]
    if any(b<=a for a,b in zip(command_stamps,command_stamps[1:])) or any(r['frame_id']!='odom' for r in odom):
        raise ValueError('invalid mission odometry')
    entries = []
    for window in (1, 3, 5):
        for r, t in zip(odom, stamps):
            if not start+window*SECOND <= t <= stop:
                continue
            earlier = associated(odom,stamps,t-window*SECOND,50_000_000)
            if earlier is None:
                continue
            a = int(earlier['timestamp_ns'])
            reference = integrate(commands,a,t,command_stamps)
            if reference is None:
                continue
            # This residual uses only command and odometry timestamps through t.
            # The archive does not establish wall-time callback ordering.
            estimate = local_delta(earlier,r)
            position,yaw = error(estimate,reference)
            g0,g1 = associated(ground,truth_stamps,a),associated(ground,truth_stamps,t)
            if g0 is None or g1 is None:
                continue
            actual = local_delta(g0,g1,truth=True)
            estimate_error,estimate_yaw = error(estimate,actual)
            command_error,command_yaw = error(reference,actual)
            entries.append(dict(window_s=window,elapsed_s=(t-start)/SECOND,
                                command_odom_residual_m=position,command_odom_yaw_deg=yaw,
                                odom_truth_error_m=estimate_error,odom_truth_yaw_deg=estimate_yaw,
                                command_truth_error_m=command_error,command_truth_yaw_deg=command_yaw))
    summary = {}
    for window in (1,3,5):
        group = [r for r in entries if r['window_s']==window]
        values = {}
        for k in ('command_odom_residual_m','odom_truth_error_m','command_truth_error_m'):
            data = [r[k] for r in group]
            values[k] = {'median':median(data),'max':max(data)} if data else None
        summary[str(window)]={'matched_windows':len(group),**values}
    return summary,entries


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    args=p.parse_args()
    args.output.mkdir(parents=True,exist_ok=True)
    report={'diagnostic_only':True,'motion_authorized':False,'truth_evaluation_only':True,
            'command_is_not_actuator_measurement':True,'arms':{}}
    for arm in ('clean_baseline','clean_shield','fault_baseline','fault_shield'):
        root=args.root/arm
        mission=json.loads((root/'mission.json').read_text())
        if (root/'frontend.txt').read_text().strip()!='openvins':
            raise ValueError('unexpected frontend')
        summary,entries=evaluate(rows(root/'slam/odom.csv'),rows(root/'evaluation_only/truth.csv'),
                                 commands_from_rows(rows(root/'commands.csv')),
                                 mission['start_ns'],mission['end_ns'])
        report['arms'][arm]={'mission_complete':mission['mission_complete'],'windows':summary}
        if entries:
            with (args.output/f'{arm}.csv').open('w',newline='') as stream:
                writer=csv.DictWriter(stream,fieldnames=list(entries[0]))
                writer.writeheader()
                writer.writerows(entries)
    (args.output/'command_consistency.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))


if __name__=='__main__':
    main()
