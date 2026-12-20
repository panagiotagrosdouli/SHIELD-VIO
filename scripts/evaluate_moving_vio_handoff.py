"""Score a simulator-only moving handoff, with a fixed, estimated-only transform."""
import argparse
import bisect
import json
from pathlib import Path
from scripts.evaluate_saved_map_relocalization import nearest, planar, rows
from scripts.evaluate_saved_map_vio_handoff import alignment, apply, error, evaluate_handoff


def stamp(row):
    return int(row['timestamp_ns'])


def gate_with_diagnostics(graph, events, maps, prior, fresh):
    """Same fixed-transform gate, with indexed associations and explicit rejection."""
    known={int(r['node_id']) for r in graph if int(r['node_id'])>0}
    for label,seq in (('prior',prior),('fresh',fresh)):
        if len(seq)<20 or stamp(seq[-1])-stamp(seq[0])<10**9:
            return None, {'gate_reason':f'insufficient {label} epoch'}
        if any(stamp(b)<=stamp(a) for a,b in zip(seq,seq[1:])) or any(r['frame_id']!='global' for r in seq):
            return None, {'gate_reason':f'invalid {label} epoch'}
    if stamp(prior[-1])>=stamp(fresh[0]):
        return None, {'gate_reason':'overlapping epochs'}
    if not any(stamp(e)<stamp(fresh[0]) and int(e['loop_closure_id']) in known
               and int(e['ref_id'])!=int(e['loop_closure_id']) for e in events):
        return None, {'gate_reason':'missing known-map visual loop'}
    # The fresh epoch is already strictly ordered; build the index once instead
    # of rebuilding and validating the entire sequence for every map sample.
    stamps=[stamp(v) for v in fresh]
    matches=[]
    for m in maps:
        t=stamp(m)
        if t<stamps[0] or t>stamps[-1]-100_000_000 or m['frame_id']!='map':
            continue
        i=bisect.bisect_left(stamps,t)
        j=min((max(0,i-1),min(i,len(stamps)-1)),key=lambda k:abs(stamps[k]-t))
        if abs(stamps[j]-t)<=100_000_000:
            matches.append((t,planar(m),planar(fresh[j])))
    if not matches:
        return None, {'gate_reason':'missing synchronized anchor'}
    t,m,v=matches[0]
    tf=alignment(v,m)
    checks=[(s,*error(apply(tf,p),q)) for s,q,p in matches if s>=t+10**9]
    support=sorted({x[0] for x in checks})
    detail={'anchor_ns':t,'support':len(support)}
    if checks:
        detail.update(max_map_disagreement_m=max(x[1] for x in checks),
                      max_map_yaw_disagreement_deg=max(x[2] for x in checks))
    if len(support)<3 or support[-1]-support[0]<10**9:
        return None, detail | {'gate_reason':'insufficient post-anchor support'}
    if any(x[1]>.15 or x[2]>10 for x in checks):
        first=next(x for x in checks if x[1]>.15 or x[2]>10)
        return None, detail | {'gate_reason':'fixed-transform disagreement',
                               'first_rejected_pair_ns':first[0],
                               'first_rejected_position_m':first[1],
                               'first_rejected_yaw_deg':first[2]}
    return {'anchor_ns':t,'map_from_vio':list(tf),'last_pair_ns':support[-1],'support':len(support)}, detail | {'gate_reason':'passed'}


def gate(graph, events, maps, prior, fresh):
    """Causal gate. No simulator truth or command data accepted by this function."""
    return gate_with_diagnostics(graph,events,maps,prior,fresh)[0]


def evaluate_moving(graph,mapping_truth,events,maps,prior,fresh,truth,receipt,commands):
    out={'passed':False,'confirmatory':False,'truth_evaluation_only':True,'motion_authorized_for_deployment':False}
    if receipt.get('status')!='completed' or not receipt.get('start_ns') or not receipt.get('stop_ns'):
        out.update(reason='bounded simulator motion did not complete',motion_status=receipt.get('status'),interlock=receipt.get('interlock'))
        start,end=receipt.get('start_ns'),receipt.get('stop_ns')
        if start is not None and end is not None and end>=start:
            out['motion_duration_s']=(end-start)/1e9
            a,b=nearest(truth,start),nearest(truth,end)
            if a is not None and b is not None: out['aborted_truth_displacement_m']=error(planar(a,truth=True),planar(b,truth=True))[0]
            tf=receipt.get('map_from_vio')
            if tf is not None and len(tf)==3:
                checks=[]
                for m in maps:
                    t=stamp(m)
                    if start<=t<=end and m['frame_id']=='map':
                        v=nearest(fresh,t)
                        if v is not None: checks.append(error(apply(tf,planar(v)),planar(m)))
                if checks: out.update(aborted_map_pairs=len(checks),aborted_max_map_disagreement_m=max(x[0] for x in checks),aborted_max_map_yaw_disagreement_deg=max(x[1] for x in checks))
        return out
    start,end=receipt['start_ns'],receipt['stop_ns']
    if not 4.9e9<=end-start<=5.5e9:
        return out | {'reason':'unexpected motion duration'}
    nonzero=[r for r in commands if float(r['linear_x'])!=0]
    times=[stamp(r) for r in nonzero]
    if (not times or times[0]!=start or times[-1]<end-500_000_000 or times[-1]>=end
            or any(b<a or b-a>500_000_000 for a,b in zip(times,times[1:]))
            or any(float(r['linear_x'])!=.08 or r['reason']!='bounded_motion' for r in nonzero)
            or not any(r['reason']=='completed' and stamp(r)==end and float(r['linear_x'])==0 for r in commands)):
        return out | {'reason':'missing or inconsistent bounded command evidence'}
    prefix=lambda seq:[r for r in seq if stamp(r)<start]
    if receipt.get('bootstrap_required'):
        from scripts.bootstrap_zupt_evidence import ready
        if not ready(receipt.get('bootstrap_cutoff_ns'),prefix(maps),prefix(fresh),start):
            return out | {'reason':'bootstrap cutoff not supported before motion'}
    pre=gate(graph,prefix(events),prefix(maps),prior,prefix(fresh))
    if pre is None or pre['anchor_ns']!=receipt['anchor_ns'] or len(receipt['map_from_vio'])!=3 or any(abs(a-b)>1e-8 for a,b in zip(pre['map_from_vio'],receipt['map_from_vio'])):
        return out | {'reason':'no reproducible causal pre-motion transform'}
    # Use original stationary scoring on the stationary prefix, not the moving phase.
    stationary=evaluate_handoff(graph,mapping_truth,prefix(events),prefix(maps),prior,prefix(fresh),prefix(truth))
    out['stationary_prefix']=stationary
    if not stationary['passed']:
        return out | {'reason':'stationary prefix failed independent evaluation'}
    anchor=min((r for r in graph if r['timestamp_ns']),key=stamp)
    ref=nearest(mapping_truth,stamp(anchor))
    begin=nearest(truth,start); finish=nearest(truth,end)
    if ref is None or begin is None or finish is None:
        return out | {'reason':'truth coverage missing'}
    world_from_map=alignment(planar(anchor),planar(ref,truth=True))
    displacement=error(planar(begin,truth=True),planar(finish,truth=True))[0]
    out['truth_displacement_m']=displacement
    checks=[]
    for m in maps:
        t=stamp(m)
        if not start<=t<=end+10**9 or m['frame_id']!='map':
            continue
        v=nearest(fresh,t); gt=nearest(truth,t)
        if v is not None and gt is not None:
            aligned=apply(pre['map_from_vio'],planar(v))
            checks.append((t,*error(aligned,planar(m)),*error(apply(world_from_map,aligned),planar(gt,truth=True))))
    ts=sorted({c[0] for c in checks})
    out['moving_pairs']=len(ts)
    if checks:
        out.update(max_map_disagreement_m=max(c[1] for c in checks),max_map_yaw_disagreement_deg=max(c[2] for c in checks),max_truth_error_m=max(c[3] for c in checks),max_truth_yaw_error_deg=max(c[4] for c in checks))
    out['passed']=(.25<=displacement<=.55 and len(ts)>=4 and ts[-1]-ts[0]>=3e9 and ts[0]-start<=1.5e9 and ts[-1]>=end-1.5e9 and all(c[1]<=.15 and c[2]<=10 and c[3]<=.5 and c[4]<=20 for c in checks))
    if not out['passed']:
        out['reason']='insufficient motion, coverage or fixed-transform agreement'
    return out


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source',type=Path,required=True); p.add_argument('--trial',type=Path,required=True)
    a=p.parse_args(); s,t=a.source,a.trial
    try:
        r=json.loads((t/'epoch_processes.json').read_text())
        if r['prior_pid']==r['fresh_pid'] or not r['prior_group_stopped'] or r['motion_authorized']:
            raise ValueError('invalid process isolation')
        motion=json.loads((t/'motion_receipt.json').read_text())
        profile=json.loads((t/'openvins/config/fresh_zupt_receipt.json').read_text())
        if bool(profile['bootstrap_only'])!=bool(motion.get('bootstrap_required')):
            raise ValueError('fresh ZUPT profile does not match motion policy')
        if profile['bootstrap_only'] and motion.get('status')=='completed':
            from scripts.bootstrap_zupt_evidence import cutoff_from_log
            if cutoff_from_log((t/'fresh_openvins.log').read_text(errors='replace'))!=motion.get('bootstrap_cutoff_ns') or motion.get('bootstrap_cutoff_ns') is None:
                raise ValueError('missing or inconsistent upstream bootstrap cutoff marker')
        report=evaluate_moving(rows(s/'slam/optimized_graph.csv'),rows(s/'evaluation_only/truth.csv'),rows(t/'events.csv'),rows(t/'poses.csv'),rows(t/'prior_vio.csv'),rows(t/'fresh_vio.csv'),rows(t/'evaluation_only/truth.csv'),motion,rows(t/'motion_commands.csv'))
        report['zupt_profile']=profile['profile']
    except (OSError,ValueError,KeyError,TypeError) as exc:
        report={'passed':False,'reason':str(exc)}
    (t/'moving_report.json').write_text(json.dumps(report,indent=2)+'\n'); print(json.dumps(report,indent=2))
    raise SystemExit(0 if report['passed'] else 1)


if __name__=='__main__':
    main()
