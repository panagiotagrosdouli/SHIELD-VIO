"""Replay prospective map correction consensus on actual moving-pilot evidence."""
import argparse
import json
from pathlib import Path
from scripts.diagnose_moving_recovery import index,nearest_at
from scripts.evaluate_moving_vio_handoff import stamp
from scripts.evaluate_saved_map_relocalization import planar,rows
from shield_vio.ros2.map_correction_shadow import CorrectionShadow,Observation


def replay(maps,vio,stereo,receipt):
    report={'motion_authorized':False,'diagnostic_only':True,'truth_used':False,'trial_status':receipt.get('status')}
    if not stereo: return report|{'reason':'missing independent stereo odometry','observations':0,'candidate_count':0},[]
    v,s=index(vio),index(stereo); index(maps); tracker=CorrectionShadow(); trace=[]
    for m in maps:
        t=stamp(m)
        if m['frame_id']!='map': continue
        a,b=nearest_at(v,t),nearest_at(s,t)
        if a is None or b is None or a['frame_id']!='global' or b['frame_id']!='odom' or b.get('child_frame_id')!='base_link' or abs(stamp(a)-stamp(b))>100_000_000: continue
        result=tracker.step(Observation(t,planar(a),planar(b),planar(m)))
        trace.append({'timestamp_ns':t,**result})
    start,end=receipt.get('start_ns'),receipt.get('stop_ns')
    during=[r for r in trace if start is not None and end is not None and start<=r['timestamp_ns']<=end]
    return report|{'observations':len(trace),'candidate_count':sum(r['candidate'] is not None for r in trace),'moving_observations':len(during),'moving_candidates':sum(r['candidate'] is not None for r in during),'moving_reasons':[r['reason'] for r in during]},trace


def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--trial',type=Path,required=True); p.add_argument('--output',type=Path,required=True); a=p.parse_args(); t=a.trial
    try:
        report,trace=replay(rows(t/'poses.csv'),rows(t/'fresh_vio.csv'),rows(t/'stereo_odom.csv') if (t/'stereo_odom.csv').exists() else [],json.loads((t/'motion_receipt.json').read_text()))
    except (OSError,ValueError,TypeError,KeyError) as exc: report,trace={'diagnostic_only':True,'motion_authorized':False,'reason':str(exc)},[]
    a.output.mkdir(parents=True,exist_ok=True); (a.output/'map_correction_shadow.json').write_text(json.dumps(report,indent=2)+'\n'); (a.output/'map_correction_trace.json').write_text(json.dumps(trace,indent=2)+'\n'); print(json.dumps(report,indent=2))


if __name__=='__main__': main()
