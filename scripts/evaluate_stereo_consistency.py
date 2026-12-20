"""Offline truth validation for live stereo/VIO residuals and archived pose pairs."""
import argparse
import bisect
import csv
import json
import math
from pathlib import Path
from statistics import median

from scripts.evaluate_mission_command_consistency import associated, local_delta, timestamp_index
from scripts.evaluate_saved_map_relocalization import rows

SECOND=1_000_000_000
WINDOWS=(1,3,5)


def archived_windows(vio,stereo,start,stop):
    """Exact common timestamps only; archive has no tracking-quality/arrival data."""
    if start>=stop or not vio or not stereo:
        raise ValueError('missing motion evidence')
    timestamp_index(vio)
    timestamp_index(stereo)
    if any(r['frame_id']!='global' for r in vio) or any(
            r['frame_id']!='odom' or r['child_frame_id']!='base_link' for r in stereo):
        raise ValueError('unexpected estimator frame')
    v={int(r['timestamp_ns']):r for r in vio}
    s={int(r['timestamp_ns']):r for r in stereo}
    history=[]
    out=[]
    for t in sorted(v.keys() & s.keys()):
        if not start<=t<=stop:
            continue
        if history and t-history[-1]>250_000_000:
            history=[]
        history.append(t)
        for w in WINDOWS:
            target=t-w*SECOND
            i=bisect.bisect_right(history,target)-1
            if i<0 or target-history[i]>100_000_000:
                continue
            a=history[i]
            vd=local_delta(v[a],v[t])
            sd=local_delta(s[a],s[t])
            out.append(dict(stamp_ns=t,anchor_ns=a,vio_stamp_ns=t,vio_anchor_ns=a,
                            window_s=w,vio_dx_m=vd[0],vio_dy_m=vd[1],
                            stereo_dx_m=sd[0],stereo_dy_m=sd[1],
                            residual_m=math.dist(vd[:2],sd[:2])))
    return out


def evaluate(trace,truth,start,stop):
    if start>=stop or not truth:
        raise ValueError('missing truth or invalid trial interval')
    stamps=timestamp_index(truth)
    last={}
    last_wall=-math.inf
    scored=[]
    missed=0
    eligible=0
    for r in trace:
        t,a,vt,va,w=(int(r[k]) for k in ('stamp_ns','anchor_ns','vio_stamp_ns','vio_anchor_ns','window_s'))
        sv=tuple(float(r[k]) for k in ('stereo_dx_m','stereo_dy_m'))
        vv=tuple(float(r[k]) for k in ('vio_dx_m','vio_dy_m'))
        residual=float(r['residual_m'])
        if (w not in WINDOWS or t<=last.get(w,-1) or not w*SECOND<=t-a<=w*SECOND+100_000_000
                or not 0<=t-vt<=50_000_000 or not 0<=a-va<=50_000_000 or va>=vt
                or not all(math.isfinite(x) for x in (*sv,*vv,residual))
                or not math.isclose(residual,math.dist(sv,vv),abs_tol=1e-8)):
            raise ValueError('invalid stereo diagnostic trace')
        if 'arrival_wall_s' in r:
            wall=float(r['arrival_wall_s'])
            if not math.isfinite(wall) or wall<last_wall:
                raise ValueError('nonmonotonic live arrival order')
            last_wall=wall
        last[w]=t
        if min(a,va)<start or max(t,vt)>stop:
            continue
        eligible+=1
        g=[associated(truth,stamps,x,50_000_000) for x in (a,t,va,vt)]
        if any(x is None for x in g):
            missed+=1
            continue
        sg=local_delta(g[0],g[1],truth=True)[:2]
        vg=local_delta(g[2],g[3],truth=True)[:2]
        se,ve=math.dist(sv,sg),math.dist(vv,vg)
        scored.append(dict(window_s=w,stamp_ns=t,anchor_ns=a,vio_stamp_ns=vt,vio_anchor_ns=va,
                           residual_m=residual,stereo_truth_error_m=se,vio_truth_error_m=ve,
                           truth_interval_difference_m=math.dist(sg,vg),
                           truth_translation_m=math.hypot(*sg)))
    summaries={}
    for w in WINDOWS:
        group=[r for r in scored if r['window_s']==w]
        data={}
        for key in ('residual_m','stereo_truth_error_m','vio_truth_error_m','truth_interval_difference_m'):
            values=[r[key] for r in group]
            data[key]={'median':median(values),'max':max(values)} if values else None
        summaries[str(w)]={'matched_windows':len(group),
                           'vio_larger_error_windows':sum(r['vio_truth_error_m']>r['stereo_truth_error_m'] for r in group),
                           'stereo_larger_error_windows':sum(r['stereo_truth_error_m']>r['vio_truth_error_m'] for r in group),
                           **data}
    return {'eligible_windows':eligible,'missing_truth_windows':missed,'windows':summaries},scored


def save_csv(path,data):
    if data:
        with path.open('w',newline='') as stream:
            writer=csv.DictWriter(stream,fieldnames=list(data[0]))
            writer.writeheader()
            writer.writerows(data)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    source=p.add_mutually_exclusive_group(required=True)
    source.add_argument('--repeatability-root',type=Path)
    source.add_argument('--live-root',type=Path)
    p.add_argument('--output',type=Path,required=True)
    args=p.parse_args()
    args.output.mkdir(parents=True,exist_ok=True)
    report={'diagnostic_only':True,'motion_authorized':False,'truth_evaluation_only':True,'cases':{}}
    if args.repeatability_root:
        report['input']='archived_pose_pairs_no_arrival_or_quality_evidence'
        for name in ('repeat-1','repeat-2','repeat-3'):
            trial=args.repeatability_root/name
            receipt=json.loads((trial/'motion_receipt.json').read_text())
            verdict=json.loads((trial/'moving_report.json').read_text())
            source_info=json.loads((trial/'receipt.json').read_text())
            if (source_info['source_map_sha256']!='ddbc8885d902fb69b26ba7aa16a22108449905a6ef32d809ffdbb8999e7c2a03'
                    or source_info['source_world_sha256']!='c809e331dfab492169ec8328b11be384341f02f933c9375cafed5e42f649a443'
                    or source_info['motion_authorized'] or not receipt['simulation_only']):
                raise ValueError('unexpected repeatability provenance')
            start,stop=receipt['start_ns'],receipt['stop_ns']
            trace=archived_windows(rows(trial/'fresh_vio.csv'),rows(trial/'stereo_odom.csv'),start,stop)
            summary,scored=evaluate(trace,rows(trial/'evaluation_only/truth.csv'),start,stop)
            report['cases'][name]={'original_moving_passed':verdict['passed'],**summary}
            save_csv(args.output/f'{name}.csv',scored)
    else:
        report['input']='actual_live_arrival_ordered_observer'
        root=args.live_root
        mission=json.loads((root/'mission/mission.json').read_text())
        observer=json.loads((root/'stereo-observer/live_stereo_consistency.json').read_text())
        report['source_revision']=(root/'repository-revision.txt').read_text().strip()
        if observer['motion_authorized'] or observer['truth_used'] or not observer['diagnostic_only']:
            raise ValueError('unexpected observer provenance')
        trace=rows(root/'stereo-observer/live_stereo_consistency.csv')
        if any(sum(int(r['window_s'])==w for r in trace)!=observer['counts'].get(f'window_{w}_supported',0)
               for w in WINDOWS):
            raise ValueError('inconsistent observer window counts')
        summary,scored=evaluate(trace,rows(root/'mission/evaluation_only/truth.csv'),
                                mission['start_ns'],mission['end_ns'])
        report['cases']['live']={'original_mission_complete':mission['mission_complete'],**summary}
        save_csv(args.output/'live.csv',scored)
    (args.output/'stereo_truth_score.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))


if __name__=='__main__':
    main()
