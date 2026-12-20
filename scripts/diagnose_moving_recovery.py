"""Read-only per-run displacement diagnostic for completed or aborted Gazebo recovery.

This never alters an estimator, a controller, or a PASS/FAIL decision.
All relative displacement comparisons use the same observed motion interval.
"""
import argparse
import bisect
import csv
import hashlib
import json
from pathlib import Path
import re
from scripts.evaluate_saved_map_relocalization import planar, rows
from scripts.evaluate_saved_map_vio_handoff import alignment, apply, error


def index(seq):
    stamps=[int(r['timestamp_ns']) for r in seq]
    if any(b<=a for a,b in zip(stamps,stamps[1:])): raise ValueError('nonmonotonic pose evidence')
    return stamps,seq


def nearest_at(indexed,t,tol=100_000_000):
    stamps,seq=indexed
    if not stamps: return None
    n=bisect.bisect_left(stamps,t); i=min((max(0,n-1),min(n,len(stamps)-1)),key=lambda i:abs(stamps[i]-t))
    return seq[i] if abs(stamps[i]-t)<=tol else None


def diagnostics(receipt,vio,maps,truth,commands,log,world_from_map=None,stereo=None):
    out={'motion_status':receipt.get('status'),'diagnostic_only':True,'truth_evaluation_only':True,'samples':0,
         'zupt_accepted_log_count':len(re.findall(r'\[ZUPT\]: accepted',log)),
         'bootstrap_closed_markers':re.findall(r'\[SHIELD-ZUPT\] bootstrap closed at (\d+\.\d+)',log)}
    start,end=receipt.get('start_ns'),receipt.get('stop_ns')
    if start is None or end is None or end<=start: return out | {'reason':'no bounded motion interval'},[]
    out['motion_duration_s']=(end-start)/1e9
    v,g=index(vio),index(truth)
    a,b=nearest_at(v,start),nearest_at(g,start)
    z,w=nearest_at(v,end),nearest_at(g,end)
    if any(x is None for x in (a,b,z,w)): return out | {'reason':'missing endpoint VIO/truth association'},[]
    init_v,init_g=planar(a),planar(b,truth=True)
    out['vio_displacement_m']=error(init_v,planar(z))[0]; out['truth_displacement_m']=error(init_g,planar(w,truth=True))[0]
    if out['truth_displacement_m']>.01: out['vio_translation_ratio']=out['vio_displacement_m']/out['truth_displacement_m']
    tf=receipt.get('map_from_vio'); index(maps); paired=[]
    stereo_index=index(stereo) if stereo is not None else None
    if stereo_index is not None:
        sa,sb=nearest_at(stereo_index,start),nearest_at(stereo_index,end)
        if sa is not None and sb is not None: out['stereo_odom_displacement_m']=error(planar(sa),planar(sb))[0]
    for r in maps:
        t=int(r['timestamp_ns'])
        if not start<=t<=end or r['frame_id']!='map': continue
        x,y=nearest_at(v,t),nearest_at(g,t)
        if x is None or y is None: continue
        pv,pm,pg=planar(x),planar(r),planar(y,truth=True)
        residual=error(apply(tf,pv),pm)[0] if tf is not None else None
        pair_errors=(error(apply(world_from_map,pm),pg)[0],error(apply(world_from_map,apply(tf,pv)),pg)[0]) if world_from_map is not None and tf is not None else (None,None)
        paired.append((t,pv,pm,pg,residual,*pair_errors))
    out['samples']=len(paired)
    if paired:
        t0,v0,m0,g0,*_=paired[0]
        # For this series all three start at the FIRST COMMON map timestamp,
        # unlike endpoint displacement which uses command start/stop.
        series=[{'elapsed_s':(t-t0)/1e9,'vio_m':error(v0,pv)[0],'rtabmap_m':error(m0,pm)[0],'truth_m':error(g0,pg)[0],'map_vio_residual_m':r,'map_truth_error_m':me,'vio_truth_error_m':ve} for t,pv,pm,pg,r,me,ve in paired]
        out['common_window_s']=(paired[-1][0]-t0)/1e9
        if tf is not None: out['max_map_vio_residual_m']=max(row['map_vio_residual_m'] for row in series)
        if world_from_map is not None and tf is not None:
            out['max_map_truth_error_m']=max(row['map_truth_error_m'] for row in series)
            out['max_vio_truth_error_m']=max(row['vio_truth_error_m'] for row in series)
        out['common_window_end_displacements_m']={k:series[-1][k] for k in ('vio_m','rtabmap_m','truth_m')}
    else: series=[]
    active=[r for r in commands if r.get('timestamp_ns') and float(r['linear_x'])!=0]
    out['nonzero_command_count']=len(active)
    out['last_command_reason']=commands[-1]['reason'] if commands else None
    out['interlock']=receipt.get('interlock')
    return out,series


def write_outputs(out,report,series):
    out.mkdir(parents=True,exist_ok=True)
    (out/'diagnostic.json').write_text(json.dumps(report,indent=2)+'\n')
    with (out/'motion_displacement.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=['elapsed_s','vio_m','rtabmap_m','truth_m','map_vio_residual_m','map_truth_error_m','vio_truth_error_m']); w.writeheader(); w.writerows(series)
    if series:
        import matplotlib
        matplotlib.use('Agg')
        import matplotlib.pyplot as plt
        fig,axes=plt.subplots(2,1,figsize=(8,6),sharex=True,layout='constrained')
        for k,name in [('truth_m','Gazebo truth'),('vio_m','OpenVINS'),('rtabmap_m','RTAB-Map')]: axes[0].plot([r['elapsed_s'] for r in series],[r[k] for r in series],marker='o',label=name)
        axes[0].set_ylabel('Relative displacement (m)'); axes[0].legend(); axes[0].grid(alpha=.25)
        if report.get('max_map_vio_residual_m') is not None:
            axes[1].plot([r['elapsed_s'] for r in series],[r['map_vio_residual_m'] for r in series],marker='o',label='Map–VIO disagreement'); axes[1].axhline(.15,color='crimson',linestyle='--',label='Existing pilot gate'); axes[1].legend()
        if report.get('max_map_truth_error_m') is not None:
            for k,name in [('map_truth_error_m','RTAB-Map vs truth'),('vio_truth_error_m','OpenVINS vs truth')]: axes[1].plot([r['elapsed_s'] for r in series],[r[k] for r in series],marker='o',label=name)
            axes[1].legend()
        axes[1].set(xlabel='Time since first common observation (s)',ylabel='Position residual (m)'); axes[1].grid(alpha=.25)
        fig.suptitle('Recovery motion diagnostic: '+str(report.get('motion_status'))); fig.savefig(out/'motion_displacement.png',dpi=180); plt.close(fig)


def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--trial',type=Path,required=True); p.add_argument('--output',type=Path,required=True); p.add_argument('--source',type=Path); a=p.parse_args(); t=a.trial
    try:
        world_from_map=None
        if a.source is not None:
            provenance=json.loads((t/'receipt.json').read_text())
            if hashlib.sha256((a.source/'map.db').read_bytes()).hexdigest()!=provenance['source_map_sha256']: raise ValueError('source map hash mismatch')
            graph=rows(a.source/'slam/optimized_graph.csv'); mapping_truth=rows(a.source/'evaluation_only/truth.csv')
            anchor=min((r for r in graph if r['timestamp_ns']),key=lambda r:int(r['timestamp_ns'])); ref=nearest_at(index(mapping_truth),int(anchor['timestamp_ns']))
            if ref is None: raise ValueError('missing original mapping truth anchor')
            world_from_map=alignment(planar(anchor),planar(ref,truth=True))
        stereo=rows(t/'stereo_odom.csv') if (t/'stereo_odom.csv').exists() else None
        report,series=diagnostics(json.loads((t/'motion_receipt.json').read_text()),rows(t/'fresh_vio.csv'),rows(t/'poses.csv'),rows(t/'evaluation_only/truth.csv'),rows(t/'motion_commands.csv'),(t/'fresh_openvins.log').read_text(errors='replace'),world_from_map,stereo)
    except (OSError,ValueError,TypeError,KeyError) as exc: report,series={'diagnostic_only':True,'reason':str(exc)},[]
    write_outputs(a.output,report,series); print(json.dumps(report,indent=2))


if __name__=='__main__': main()
