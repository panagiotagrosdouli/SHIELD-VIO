"""Score actual arrival-ordered shadow output against archived Gazebo truth."""
import argparse
import csv
import json
import math
from pathlib import Path
from statistics import median

from scripts.evaluate_mission_command_consistency import associated, local_delta, timestamp_index
from scripts.evaluate_saved_map_relocalization import rows

WINDOWS=(1,3,5)


def score(trace, truth, start, stop):
    if start>=stop or not trace or not truth:
        raise ValueError('missing or invalid mission evidence')
    stamps=timestamp_index(truth)
    records=[]
    last={}
    last_wall=-math.inf
    moving=0
    missed=0
    supported={str(w):0 for w in WINDOWS}
    for r in trace:
        t,a,w=int(r['stamp_ns']),int(r['anchor_ns']),int(r['window_s'])
        wall=float(r['arrival_wall_s'])
        duration=float(r['duration_s'])
        cmd=tuple(float(r[k]) for k in ('command_dx_m','command_dy_m'))
        odom=tuple(float(r[k]) for k in ('odom_dx_m','odom_dy_m'))
        residual=float(r['residual_m'])
        if (w not in WINDOWS or t<=last.get(w,-1) or t<=a or wall<last_wall
                or not all(math.isfinite(x) for x in (*cmd,*odom,residual,wall,duration))
                or not math.isclose(duration,(t-a)/1e9,abs_tol=1e-8)
                or not w<=duration<=w+.05000001
                or not math.isclose(residual,math.dist(cmd,odom),abs_tol=1e-8)):
            raise ValueError('invalid live shadow trace')
        last[w]=t
        last_wall=wall
        supported[str(w)]+=1
        if a<start or t>stop or math.hypot(*cmd)<=.02:
            continue
        moving+=1
        g0,g1=associated(truth,stamps,a),associated(truth,stamps,t)
        if g0 is None or g1 is None or int(g1['timestamp_ns'])<=int(g0['timestamp_ns']):
            missed+=1
            continue
        actual=local_delta(g0,g1,truth=True)[:2]
        eo,ec=math.dist(odom,actual),math.dist(cmd,actual)
        records.append(dict(window_s=w,stamp_ns=t,anchor_ns=a,arrival_wall_s=wall,
                            truth_start_offset_ns=int(g0['timestamp_ns'])-a,
                            truth_end_offset_ns=int(g1['timestamp_ns'])-t,
                            residual_m=residual,odom_truth_error_m=eo,command_truth_error_m=ec,
                            residual_truth_error_difference_m=abs(residual-eo)))
    summary={}
    for w in WINDOWS:
        group=[r for r in records if r['window_s']==w]
        data={}
        for key in ('residual_m','odom_truth_error_m','command_truth_error_m',
                    'residual_truth_error_difference_m'):
            values=[r[key] for r in group]
            data[key]={'median':median(values),'max':max(values)} if values else None
        summary[str(w)]={'moving_matched_windows':len(group),**data}
    return {'supported_trace_windows':supported,'moving_command_windows':moving,
            'missing_truth_windows':missed,'windows':summary},records


def first_hold_context(commands, records, mission):
    """Compare same-host wall arrival, not just simulation stamps, to cancellation."""
    state=mission.get('recovery_supervisor_state')
    if not state:
        return {'available':False,'reason':'no recorded recovery state'}
    hits=[r for r in commands if r['state']==state
          and mission['start_ns']<=int(r['sim_ns'])<=mission['end_ns']]
    if not hits:
        return {'available':False,'reason':'no matching command log state'}
    first=hits[0]
    stamp,wall=int(first['sim_ns']),float(first['wall_s'])
    if not math.isfinite(wall):
        raise ValueError('invalid hold wall timestamp')
    windows={}
    for w in WINDOWS:
        group=[r for r in records if r['window_s']==w and r['stamp_ns']<=stamp
               and r['arrival_wall_s']<=wall]
        windows[str(w)]={'pre_hold_windows':len(group),
                         'max_residual_m':max((r['residual_m'] for r in group),default=None),
                         'last_residual_m':group[-1]['residual_m'] if group else None,
                         'last_arrival_lead_s':wall-group[-1]['arrival_wall_s'] if group else None}
    return {'available':True,'state':state,'sim_ns':stamp,'wall_s':wall,
            'visual_features':int(first['visual_features']),
            'heuristic_score':float(first['heuristic_score']),
            'scan_ok':bool(int(first['scan_ok'])),'map_ok':bool(int(first['map_ok'])),
            'sensor_ok':bool(int(first['sensor_ok'])),
            'applied_zero':float(first['applied_v'])==float(first['applied_w'])==0.,
            'windows':windows}



def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    args=p.parse_args()
    root=args.root
    observer=json.loads((root/'observer/live_command_consistency.json').read_text())
    verdict=json.loads((root/'shadow-verdict.json').read_text())
    mission=json.loads((root/'mission/mission.json').read_text())
    if (not observer['diagnostic_only'] or observer['motion_authorized'] or observer['truth_used']
            or not verdict['diagnostic_passed'] or verdict['motion_authorized'] or verdict['truth_used']
            or not mission['mission_started']
            or verdict['original_mission_complete']!=mission['mission_complete']):
        raise ValueError('invalid diagnostic provenance')
    summary,records=score(rows(root/'observer/live_command_consistency.csv'),
                          rows(root/'mission/evaluation_only/truth.csv'),mission['start_ns'],mission['end_ns'])
    if summary['moving_command_windows']!=verdict['moving_command_windows']:
        raise ValueError('inconsistent moving window count')
    if any(n!=observer['counts'].get(f'window_{w}_supported',0)
           for w,n in summary['supported_trace_windows'].items()):
        raise ValueError('inconsistent supported window count')
    report={'diagnostic_only':True,'motion_authorized':False,'truth_evaluation_only':True,
            'source_mission_complete':mission['mission_complete'],
            'source_revision':(root/'repository-revision.txt').read_text().strip(),
            'live_diagnostic_passed':True,**summary,
            'first_hold_context':first_hold_context(rows(root/'mission/commands.csv'),records,mission)}
    args.output.mkdir(parents=True,exist_ok=True)
    (args.output/'live_shadow_truth_score.json').write_text(json.dumps(report,indent=2)+'\n')
    if records:
        with (args.output/'scored_windows.csv').open('w',newline='') as stream:
            writer=csv.DictWriter(stream,fieldnames=list(records[0]))
            writer.writeheader()
            writer.writerows(records)
    print(json.dumps(report,indent=2))


if __name__=='__main__':
    main()
