"""Offline-only validation of the post-cancel observation against simulator truth."""
import argparse
import csv
import json
import math
from pathlib import Path

from shield_vio.ros2.post_hold_observer import SECOND, blackout_cancel


def read_rows(path):
    with path.open(newline='') as stream:
        return list(csv.DictReader(stream))


def covered(stamps, start, end, gap):
    return (len(stamps)>=2 and stamps[0]-start<=gap and end-stamps[-1]<=gap
            and all(0<=b-a<=gap for a,b in zip(stamps,stamps[1:])))


def evaluate(mission, observation, faults, commands, truth):
    if not blackout_cancel(mission):
        return {'passed':False,'reason':'no confirmed blackout cancellation'}
    start=mission['start_ns']
    blackout=start+25*SECOND
    restored=start+30*SECOND
    end=observation.get('observation_end_ns',0)
    holds=[int(r['sim_ns']) for r in commands if r['state']=='HOLD_RELOCALIZE'
           and blackout<=int(r['sim_ns'])<=mission['end_ns']]
    if not holds or end<restored+2*SECOND:
        return {'passed':False,'reason':'missing hold or post-restoration interval'}
    hold=holds[0]
    segment=[r for r in commands if hold<=int(r['sim_ns'])<=end]
    zero=bool(segment) and all(float(r[k])==0 for r in segment for k in ('applied_v','applied_w'))
    cmd_covered=covered([int(r['sim_ns']) for r in segment],hold,end,500_000_000)
    sides={}
    for side in ('left','right'):
        black=[r for r in faults if r['stream']==side and r['applied_fault']=='camera_blackout'
               and blackout<=int(r['stamp_ns'])<restored and float(r['source_value'])>0
               and float(r['published_value'])==0]
        normal=[r for r in faults if r['stream']==side and r['applied_fault']=='none'
                and restored<=int(r['stamp_ns'])<=end]
        sides[side]={'blackout_rows':len(black),'post_blackout_normal_relay_rows':len(normal)}
    samples=[r for r in truth if hold<=int(r['timestamp_ns'])<=end]
    positions=[(float(r['x']),float(r['y'])) for r in samples]
    finite=bool(positions) and all(math.isfinite(v) for p in positions for v in p)
    truth_covered=covered([int(r['timestamp_ns']) for r in samples],hold,end,100_000_000)
    displacement=max(math.dist(positions[0],p) for p in positions) if finite else None
    relay=all(v['blackout_rows']>=2 and v['post_blackout_normal_relay_rows']>=2 for v in sides.values())
    passed=bool(observation.get('passed') is True and observation.get('motion_authorized') is False
                and observation.get('truth_used') is False and relay and zero and cmd_covered and truth_covered
                and displacement is not None and displacement<=.1)
    return {'passed':passed,'diagnostic_only':True,'motion_authorized':False,
            'original_mission_complete':False,'truth_used_offline_only':True,
            'camera_relay':sides,'zero_applied_commands':zero,'command_coverage':cmd_covered,
            'truth_coverage':truth_covered,'max_planar_displacement_m':displacement,
            'displacement_limit_m':.1,'hold_start_ns':hold,'observation_end_ns':end,
            'runtime_health_passed':observation.get('passed') is True}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mission-dir',type=Path,required=True)
    args=parser.parse_args()
    root=args.mission_dir
    report=evaluate(json.loads((root/'mission.json').read_text()),
                    json.loads((root/'post_hold/post_hold_report.json').read_text()),
                    read_rows(root/'faults.csv'),read_rows(root/'commands.csv'),
                    read_rows(root/'evaluation_only/truth.csv'))
    (root/'post_hold_verdict.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))
    raise SystemExit(0 if report['passed'] else 1)


if __name__=='__main__':
    main()
