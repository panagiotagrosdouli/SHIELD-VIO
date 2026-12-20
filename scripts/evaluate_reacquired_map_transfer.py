"""Non-actuating candidate map/odom transfer after a separate saved-map restart."""
import argparse
import bisect
import hashlib
import json
import math
from pathlib import Path

from scripts.evaluate_moving_vio_handoff import gate, stamp
from scripts.evaluate_saved_map_relocalization import nearest, planar, rows
from scripts.evaluate_saved_map_vio_handoff import alignment, apply, error
from shield_vio.ros2.recovery_contract import EpochTransfer, compose, inverse, distance


def candidate(graph,old_events,old_maps,prior,fresh,new_events,new_maps,motion,stop,process):
    """No truth inputs. A successful candidate is NOT permission to move."""
    out={'passed':False,'diagnostic_only':True,'motion_authorized':False,'truth_used':False}
    if (stop.get('confirmed') is not True or stop.get('truth_used') is not False
            or stop.get('motion_authorized') is not False or stop.get('stop_ns')!=motion.get('stop_ns')
            or not process.get('prior_group_stopped') or not process.get('fresh_source_copy')
            or process.get('motion_authorized') is not False
            or not isinstance(process.get('prior_pid'),int) or not isinstance(process.get('fresh_pid'),int)
            or process['prior_pid']==process['fresh_pid']):
        return out | {'reason':'unverified stop or new map process'}
    start=motion['start_ns']
    prefix=lambda seq:[r for r in seq if stamp(r)<start]
    original=gate(graph,prefix(old_events),prefix(old_maps),prior,prefix(fresh))
    if (original is None or original['anchor_ns']!=motion.get('anchor_ns')
            or len(motion.get('map_from_vio',[]))!=3
            or any(abs(a-b)>1e-8 for a,b in zip(original['map_from_vio'],motion['map_from_vio']))):
        return out | {'reason':'original fixed alignment not reproduced'}
    anchor=nearest(fresh,original['anchor_ns'])
    pre=[m for m in old_maps if m['frame_id']=='map' and 0<=stamp(prior[-1])-stamp(m)<=1_500_000_000]
    old=next((m for m in old_maps if stamp(m)==original['anchor_ns'] and m['frame_id']=='map'),None)
    if anchor is None or old is None or not pre:
        return out | {'reason':'missing original stationary seam'}
    d,a=distance(planar(pre[-1]),planar(old))
    if d>.1 or a>math.radians(5):
        return out | {'reason':'original stationary seam failed'}
    transfer=EpochTransfer.from_estimates(stamp(prior[-1]),planar(prior[-1]),stamp(anchor),
                                          planar(anchor),original['map_from_vio'])
    cutoff=stop['window_end_ns']
    if (cutoff<=motion['stop_ns'] or any(stamp(r)<=cutoff for r in (*new_maps,*new_events))):
        return out | {'reason':'new map evidence is not post-stop'}
    known={int(r['node_id']) for r in graph if int(r['node_id'])>0}
    loops=[stamp(r) for r in new_events if int(r['loop_closure_id']) in known
           and int(r['loop_closure_id'])!=int(r['ref_id'])]
    if not loops:
        return out | {'reason':'no fresh known-map visual loop'}
    stamps=[stamp(r) for r in fresh]
    m_stamps=[stamp(r) for r in new_maps]
    if (any(r['frame_id']!='global' for r in fresh) or any(b<=a for a,b in zip(stamps,stamps[1:]))
            or any(b<=a for a,b in zip(m_stamps,m_stamps[1:]))):
        return out | {'reason':'invalid or nonmonotonic new epoch evidence'}
    matched=[]
    for m in new_maps:
        t=stamp(m)
        if t<min(loops) or m['frame_id']!='map':
            continue
        i=bisect.bisect_right(stamps,t)-1
        if i>=0 and 0<=t-stamps[i]<=100_000_000 and stamps[i]>=cutoff:
            matched.append((t,planar(m),planar(fresh[i]),stamps[i]))
    if not matched:
        return out | {'reason':'no post-loop paired poses'}
    t,m,v,_=matched[0]
    tf=alignment(v,m)
    support=[(tm,*error(apply(tf,vp),mp),vt) for tm,mp,vp,vt in matched if tm>=t+10**9]
    out.update(candidate_anchor_ns=t,support=len(support),candidate_map_from_vio=list(tf))
    if len(support)<3 or support[-1][0]-support[0][0]<10**9:
        return out | {'reason':'insufficient later support'}
    continuity=[s for s in stamps if transfer.anchor_stamp<=s<=support[-1][3]]
    if not continuity or continuity[0]!=transfer.anchor_stamp or any(b-a>500_000_000 for a,b in zip(continuity,continuity[1:])):
        return out | {'reason':'fresh VIO not continuous through map restart'}
    out.update(max_map_disagreement_m=max(x[1] for x in support),
               max_map_yaw_disagreement_deg=max(x[2] for x in support))
    if any(x[1]>.15 or x[2]>10 for x in support):
        return out | {'reason':'new frozen alignment failed later observations'}
    new_map_from_odom=compose(tf,inverse(transfer.odom_from_fresh))
    shift,turn=distance(transfer.map_from_odom,new_map_from_odom)
    return out | {'passed':True,'reason':None,'support_end_ns':support[-1][0],
                  'odom_from_fresh':list(transfer.odom_from_fresh),
                  'original_map_from_odom':list(transfer.map_from_odom),
                  'candidate_map_from_odom':list(new_map_from_odom),
                  'map_transform_change_m':shift,'map_transform_change_yaw_deg':math.degrees(turn),
                  'odom_transform_changed':False}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source',type=Path,required=True)
    p.add_argument('--trial',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args()
    src,t=a.source,a.trial
    read=lambda p:json.loads(p.read_text())
    process=read(t/'reacquired/process_receipt.json')
    provenance=read(t/'receipt.json')
    digest=hashlib.sha256((src/'map.db').read_bytes()).hexdigest()
    if digest!=provenance['source_map_sha256'] or digest!=process['source_map_sha256']:
        raise ValueError('map source hash mismatch')
    result=candidate(rows(src/'slam/optimized_graph.csv'),rows(t/'events.csv'),rows(t/'poses.csv'),
                     rows(t/'prior_vio.csv'),rows(t/'fresh_vio.csv'),rows(t/'reacquired/events.csv'),
                     rows(t/'reacquired/poses.csv'),read(t/'motion_receipt.json'),read(t/'live_stop_report.json'),process)
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))
    raise SystemExit(0 if result['passed'] else 1)


if __name__=='__main__':
    main()
