"""Score a prior correction candidate at the NEXT map observation, offline only."""
import argparse
import hashlib
import json
from pathlib import Path
from statistics import mean
from scripts.diagnose_moving_recovery import index, nearest_at
from scripts.evaluate_saved_map_relocalization import planar, rows
from scripts.evaluate_saved_map_vio_handoff import alignment, apply, error
from scripts.replay_map_correction_shadow import replay


def score(trace,vio,truth,receipt,world_from_map):
    """Previous eligible candidate only; never refit against scored truth."""
    v,g=index(vio),index(truth)
    fixed=receipt['map_from_vio']; start,stop=receipt['start_ns'],receipt['stop_ns']
    records=[]
    for previous,current in zip(trace,trace[1:]):
        t0,t=previous['timestamp_ns'],current['timestamp_ns']
        # A previous map association may have consumed data up to 100 ms
        # after its nominal stamp. Leave that margin before the held-out pair.
        if not 200_000_000<t-t0<=1_500_000_000 or previous['candidate'] is None:
            continue
        a,b=nearest_at(v,t),nearest_at(g,t)
        if a is None or b is None: continue
        target=planar(b,truth=True); pose=planar(a)
        baseline=error(apply(world_from_map,apply(fixed,pose)),target)
        candidate=error(apply(world_from_map,apply(previous['candidate'],pose)),target)
        records.append({'candidate_ns':t0,'evaluation_ns':t,'moving':start<=t<=stop,
                        'fixed_error_m':baseline[0],'shadow_error_m':candidate[0],
                        'fixed_yaw_deg':baseline[1],'shadow_yaw_deg':candidate[1]})
    return records


def summarize(records):
    if not records: return {'pairs':0}
    differences=[r['shadow_error_m']-r['fixed_error_m'] for r in records]
    return {'pairs':len(records),'fixed_mean_error_m':mean(r['fixed_error_m'] for r in records),
            'shadow_mean_error_m':mean(r['shadow_error_m'] for r in records),
            'fixed_max_error_m':max(r['fixed_error_m'] for r in records),
            'shadow_max_error_m':max(r['shadow_error_m'] for r in records),
            'change_tolerance_m':.001,'improved_pairs':sum(d<-.001 for d in differences),
            'worsened_pairs':sum(d>.001 for d in differences),'unchanged_pairs':sum(abs(d)<=.001 for d in differences),
            'max_worsening_m':max(0.,max(differences))}


def evaluate(trial,source):
    receipt=json.loads((trial/'motion_receipt.json').read_text())
    provenance=json.loads((trial/'receipt.json').read_text())
    verdict=json.loads((trial/'moving_report.json').read_text())
    if hashlib.sha256((source/'map.db').read_bytes()).hexdigest()!=provenance['source_map_sha256']:
        raise ValueError('source map hash mismatch')
    graph=rows(source/'slam/optimized_graph.csv')
    anchor=min((r for r in graph if r['timestamp_ns']),key=lambda r:int(r['timestamp_ns']))
    ref=nearest_at(index(rows(source/'evaluation_only/truth.csv')),int(anchor['timestamp_ns']))
    if ref is None: raise ValueError('missing source mapping anchor')
    world=alignment(planar(anchor),planar(ref,truth=True))
    vio=rows(trial/'fresh_vio.csv')
    replay_report,trace=replay(rows(trial/'poses.csv'),vio,rows(trial/'stereo_odom.csv'),receipt)
    records=score(trace,vio,rows(trial/'evaluation_only/truth.csv'),receipt,world)
    return {'diagnostic_only':True,'motion_authorized':False,'truth_evaluation_only':True,
            'pilot_passed':verdict['passed'],'source_map_sha256':provenance['source_map_sha256'],
            'shadow_replay':replay_report,'all_next_pairs':summarize(records),
            'moving_next_pairs':summarize([r for r in records if r['moving']]),'pairs':records}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('trial','source','output'): parser.add_argument('--'+name,type=Path,required=True)
    a=parser.parse_args(); result=evaluate(a.trial,a.source)
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k!='pairs'},indent=2))


if __name__=='__main__': main()
