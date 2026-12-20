"""Score a fresh saved-map process after a confirmed stop, without motion authority."""
import argparse
import hashlib
import json
from pathlib import Path

from scripts.evaluate_saved_map_relocalization import evaluate, nearest, rows


def gate(graph,mapping_truth,events,poses,truth,motion,stop,process):
    out={'passed':False,'diagnostic_only':True,'motion_authorized':False,
         'truth_evaluation_only':True,'original_motion_status':motion.get('status')}
    if (stop.get('confirmed') is not True or stop.get('truth_used') is not False
            or stop.get('motion_authorized') is not False or stop.get('stop_ns')!=motion.get('stop_ns')
            or not process.get('prior_group_stopped') or not process.get('fresh_source_copy')
            or process.get('motion_authorized') is not False
            or not isinstance(process.get('prior_pid'),int) or not isinstance(process.get('fresh_pid'),int)
            or process['prior_pid']==process['fresh_pid']):
        return out | {'reason':'missing separately verified stop or process replacement'}
    cutoff=stop['window_end_ns']
    if (not poses or not events or cutoff<=motion['stop_ns']
            or any(int(r['timestamp_ns'])<=cutoff for r in (*poses,*events))):
        return out | {'reason':'missing or pre-stop map evidence'}
    if any(b<=a for a,b in zip([int(r['timestamp_ns']) for r in poses],
                               [int(r['timestamp_ns']) for r in poses][1:])):
        return out | {'reason':'nonmonotonic new map poses'}
    end=max(int(r['timestamp_ns']) for r in poses)
    begin=motion['stop_ns']
    g0,g1=nearest(truth,begin),nearest(truth,end)
    if g0 is None or g1 is None:
        return out | {'reason':'ground truth does not cover new map epoch'}
    held=[r for r in truth if int(g0['timestamp_ns'])<=int(r['timestamp_ns'])<=int(g1['timestamp_ns'])]
    if not held or any(int(b['timestamp_ns'])-int(a['timestamp_ns'])>100_000_000 for a,b in zip(held,held[1:])):
        return out | {'reason':'insufficient continuous evaluation-only stop evidence'}
    result=evaluate(graph,mapping_truth,events,poses,held)
    return out | {'passed':result['passed'],'reacquired':result,'new_epoch_start_ns':min(int(r['timestamp_ns']) for r in poses),
                  'new_epoch_end_ns':end,
                  'reason':None if result['passed'] else 'fresh saved-map accuracy or stationary gate failed'}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source',type=Path,required=True)
    p.add_argument('--trial',type=Path,required=True)
    a=p.parse_args()
    trial,src=a.trial,a.source
    read=lambda p:json.loads(p.read_text())
    source=read(trial/'receipt.json')
    if hashlib.sha256((src/'map.db').read_bytes()).hexdigest()!=source['source_map_sha256']:
        raise ValueError('source DB changed')
    process=read(trial/'reacquired/process_receipt.json')
    if process.get('source_map_sha256')!=source['source_map_sha256']:
        raise ValueError('new process source hash mismatch')
    result=gate(rows(src/'slam/optimized_graph.csv'),rows(src/'evaluation_only/truth.csv'),
                rows(trial/'reacquired/events.csv'),rows(trial/'reacquired/poses.csv'),
                rows(trial/'evaluation_only/truth.csv'),read(trial/'motion_receipt.json'),
                read(trial/'live_stop_report.json'),process)
    result['original_moving_passed']=read(trial/'moving_report.json')['passed']
    (trial/'reacquired/reacquisition_report.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))
    raise SystemExit(0 if result['passed'] else 1)


if __name__=='__main__':
    main()
