"""Offline local-frame motion vectors from actual synchronized Gazebo evidence."""
import argparse
import csv
import json
import math
from pathlib import Path
from scripts.evaluate_saved_map_relocalization import nearest, planar, rows
from scripts.evaluate_saved_map_vio_handoff import apply, error
from shield_vio.ros2.recovery_contract import compose, inverse


def vector(start,end):
    return compose(inverse(start),end)


def measure(vio,stereo,maps,truth,start,stop):
    if not isinstance(start,int) or not isinstance(stop,int) or start>=stop:
        raise ValueError('invalid command interval')
    if not vio or not stereo or not truth or not maps:
        raise ValueError('missing estimated or truth stream')
    if any(r['frame_id']!='global' for r in vio) or any(
            r['frame_id']!='odom' or r['child_frame_id']!='base_link' for r in stereo):
        raise ValueError('unexpected local estimator frame')
    streams={'vio':vio,'stereo':stereo,'truth':truth}
    for seq in (*streams.values(),maps):
        ts=[int(r['timestamp_ns']) for r in seq]
        if any(b<=a for a,b in zip(ts,ts[1:])):
            raise ValueError('nonmonotonic pose evidence')
    def at(t,include_map=False):
        poses={}; offsets={}
        for name,seq in (streams | {'map':maps} if include_map else streams).items():
            hit=nearest(seq,t)
            if hit is None or (name=='map' and hit['frame_id']!='map'):
                return None
            poses[name]=planar(hit,truth=name=='truth')
            offsets[name]=int(hit['timestamp_ns'])-t
        return poses,offsets
    def interval(first,last):
        a,b=first[0],last[0]
        motions={key:vector(a[key],b[key]) for key in a}
        reference=motions['truth']
        return {key:{'dx_m':v[0],'dy_m':v[1],'yaw_deg':math.degrees(v[2]),
                     'translation_m':math.hypot(*v[:2]),
                     'vector_error_m':error(v,reference)[0],
                     'yaw_error_deg':error(v,reference)[1]} for key,v in motions.items()}
    a,b=at(start),at(stop)
    if a is None or b is None:
        raise ValueError('missing synchronized command endpoints')
    result={'command_interval_s':(stop-start)/1e9,'endpoint_offsets_ns':{'start':a[1],'stop':b[1]},
            'command_vectors':interval(a,b)}
    matched=[]
    for r in maps:
        t=int(r['timestamp_ns'])
        if start<=t<=stop and r['frame_id']=='map':
            hit=at(t,True)
            if hit is not None:
                matched.append((t,hit))
    if len(matched)>=2:
        t0,first=matched[0]
        result.update(common_map_pairs=len(matched),common_map_interval_s=(matched[-1][0]-t0)/1e9,
                      common_map_vectors=interval(first,matched[-1][1]))
        trace=[]
        for t,hit in matched:
            values=interval(first,hit)
            trace.append({'elapsed_s':(t-t0)/1e9,**{f'{k}_{metric}':v[metric] for k,v in values.items()
                          for metric in ('dx_m','dy_m','vector_error_m','yaw_error_deg')}})
    else:
        result.update(common_map_pairs=len(matched)); trace=[]
    return result,trace


def rejection_diagnostic(vio,stereo,maps,truth,motion):
    """Compare the last adjacent recorded map pair, without changing the interlock."""
    interlock=motion.get('interlock',{})
    rejected=interlock.get('first_rejected_pair_ns')
    if rejected is None:
        return {'available':False,'reason':'no recorded first rejected pair'}
    prior=[int(r['timestamp_ns']) for r in maps
           if r['frame_id']=='map' and motion['anchor_ns']<=int(r['timestamp_ns'])<rejected]
    if not prior:
        return {'available':False,'reason':'no preceding post-anchor map observation'}
    previous=max(prior)
    residuals=[]
    for t in (previous,rejected):
        m=nearest(maps,t,max_ns=0)
        v=nearest(vio,t)
        if m is None or m['frame_id']!='map' or v is None:
            return {'available':False,'reason':'missing synchronized map/VIO pair'}
        position,yaw=error(apply(motion['map_from_vio'],planar(v)),planar(m))
        residuals.append({'timestamp_ns':t,'position_m':position,'yaw_deg':yaw,
                          'vio_offset_ns':int(v['timestamp_ns'])-t})
    recorded=interlock['first_rejected_position_m']
    recorded_yaw=interlock['first_rejected_yaw_deg']
    # Offline nearest pairing may differ from the live causal association.
    reproduced=(math.isclose(residuals[-1]['position_m'],recorded,abs_tol=1e-6)
                and math.isclose(residuals[-1]['yaw_deg'],recorded_yaw,abs_tol=1e-6))
    result,_=measure(vio,stereo,maps,truth,previous,rejected)
    return {'available':True,'previous_map_ns':previous,'rejected_map_ns':rejected,
            'recorded_position_m':recorded,'recorded_yaw_deg':recorded_yaw,
            'offline_residual_matches_live':reproduced,'residuals':residuals,
            'relative_motion':result['common_map_vectors'],
            'endpoint_offsets_ns':result['endpoint_offsets_ns'],
            'interval_s':result['command_interval_s']}



def evaluate(trial):
    read=lambda p:json.loads((trial/p).read_text())
    motion=read('motion_receipt.json'); verdict=read('moving_report.json')
    provenance=read('receipt.json')
    streams=[rows(trial/p) for p in ('fresh_vio.csv','stereo_odom.csv','poses.csv','evaluation_only/truth.csv')]
    result,trace=measure(*streams,motion['start_ns'],motion['stop_ns'])
    result['first_rejection']=rejection_diagnostic(*streams,motion)
    return {'diagnostic_only':True,'motion_authorized':False,'truth_evaluation_only':True,
            'pilot_passed':verdict['passed'],'motion_status':motion['status'],'zupt_profile':verdict.get('zupt_profile'),
            'source_map_sha256':provenance['source_map_sha256'],'source_world_sha256':provenance['source_world_sha256'],
            **result},trace


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--trial',type=Path,required=True); parser.add_argument('--output',type=Path,required=True)
    a=parser.parse_args()
    report,trace=evaluate(a.trial)
    a.output.mkdir(parents=True,exist_ok=True)
    (a.output/'motion_vectors.json').write_text(json.dumps(report,indent=2)+'\n')
    if trace:
        with (a.output/'motion_vectors.csv').open('w',newline='') as stream:
            writer=csv.DictWriter(stream,fieldnames=list(trace[0])); writer.writeheader(); writer.writerows(trace)
    print(json.dumps(report,indent=2))


if __name__=='__main__': main()
