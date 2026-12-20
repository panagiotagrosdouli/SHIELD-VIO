"""Aggregate three preregistered, identical-configuration simulator repetitions."""
import argparse
import hashlib
import json
from pathlib import Path

CASES=('repeat-1','repeat-2','repeat-3')
OPENVINS='69488123ed9362dd44b6f28e7f4680abbff1442b'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text())


def score(case,source_hashes):
    result={'passed':False,'moving_passed':False,'live_stop_confirmed':False,'post_motion_replan_passed':False,
            'provenance_verified':False,'motion_authorized':False}
    try:
        result['runner_exit']=int((case/'runner_exit.txt').read_text())
        receipt=read(case/'receipt.json')
        if (tuple(receipt[k] for k in ('source_map_sha256','source_world_sha256'))!=source_hashes or
                receipt['scenario']!='near' or tuple(receipt[k] for k in ('spawn_x_m','spawn_y_m','spawn_yaw_rad'))!=(.65,0.,0.) or
                receipt['spawn_provided_to_estimator'] is not False or receipt['motion_authorized'] is not False or
                (case/'openvins_revision.txt').read_text().strip()!=OPENVINS):
            raise ValueError('source, spawn or estimator revision mismatch')
        config=case/'openvins/config'
        profile=read(config/'fresh_zupt_receipt.json')
        if (profile['profile']!='bootstrap_only' or profile['bootstrap_only'] is not True or
                profile['fresh_config_sha256']!=sha(config/'fresh_estimator_config.yaml') or
                profile['prior_config_sha256']!=sha(config/'estimator_config.yaml')):
            raise ValueError('wrong or unverified bootstrap config')
        epoch=read(case/'epoch_processes.json')
        if epoch['prior_pid']==epoch['fresh_pid'] or epoch['prior_group_stopped'] is not True or epoch['motion_authorized'] is not False:
            raise ValueError('missing estimator restart evidence')
        result.update(provenance_verified=True,config_sha256=profile['fresh_config_sha256'])
        motion=read(case/'motion_receipt.json')
        moving=read(case/'moving_report.json')
        result.update(moving_passed=moving['passed'] is True and motion['status']=='completed',
                      motion_status=motion['status'],moving_reason=moving.get('reason'),
                      truth_displacement_m=moving.get('truth_displacement_m',moving.get('aborted_truth_displacement_m')),
                      max_map_disagreement_m=moving.get('max_map_disagreement_m',moving.get('aborted_max_map_disagreement_m')))
        if (case/'live_stop_report.json').is_file():
            stop=read(case/'live_stop_report.json')
            result.update(live_stop_confirmed=stop.get('confirmed') is True and stop.get('stop_ns')==motion.get('stop_ns') and stop.get('motion_authorized') is False,
                          live_stop_reason=stop.get('reason'))
        if (case/'post_motion_replan_report.json').is_file():
            plan=read(case/'post_motion_replan_report.json')
            result.update(post_motion_replan_passed=result['moving_passed'] and result['live_stop_confirmed'] and plan.get('passed') is True and plan.get('live_stop_confirmed') is True and plan.get('motion_authorized') is False,
                          replan_reason=plan.get('reason'))
        result['passed']=(result['runner_exit']==0 and result['moving_passed'] and result['live_stop_confirmed'] and result['post_motion_replan_passed'])
    except (OSError,ValueError,TypeError,KeyError) as exc:
        result['reason']=str(exc)
    return result


def summarize(root,source):
    hashes=(sha(source/'map.db'),sha(source/'world.sdf'))
    cases={name:score(root/name,hashes) for name in CASES}
    configs={c['config_sha256'] for c in cases.values() if c['provenance_verified']}
    same_config=len(configs)==1 and all(c['provenance_verified'] for c in cases.values())
    counts={key:sum(c[key] for c in cases.values()) for key in ('moving_passed','live_stop_confirmed','post_motion_replan_passed','passed')}
    return {'passed':same_config and counts['passed']==len(CASES),'confirmatory':False,'motion_authorized':False,
            'same_verified_configuration':same_config,'planned_repetitions':len(CASES),'counts':counts,
            'source_map_sha256':hashes[0],'source_world_sha256':hashes[1],'cases':cases,
            'limitation':'Same scene and configuration; independently restarted processes, not independent appearance seeds.'}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',type=Path,required=True); parser.add_argument('--source',type=Path,required=True)
    a=parser.parse_args(); result=summarize(a.root,a.source)
    (a.root/'comparison.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))
    raise SystemExit(0 if result['passed'] else 1)


if __name__=='__main__': main()
