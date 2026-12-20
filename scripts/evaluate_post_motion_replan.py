"""Offline gate for real Nav2 replan after completed bounded moving recovery."""
import argparse
import json
from pathlib import Path
from scripts.evaluate_moving_vio_handoff import stamp
from scripts.evaluate_saved_map_relocalization import nearest, planar, rows
from scripts.evaluate_saved_map_vio_handoff import error


def evaluate(motion, moving, planner, truth):
    out={'passed':False,'motion_authorized':False,'truth_evaluation_only':True}
    if moving.get('passed') is not True or motion.get('status')!='completed':
        return out | {'reason':'moving recovery failed'}
    if (planner.get('passed') is not True or planner.get('after_motion') is not True or
            planner.get('truth_used') is not False or planner.get('motion_authorized') is not False or
            planner.get('motion_stop_ns')!=motion['stop_ns'] or planner.get('frozen_map_from_vio')!=motion['map_from_vio']):
        return out | {'reason':'missing post-motion planner or frozen transform evidence'}
    plans=planner['plans']; stop=motion['stop_ns']
    if len(plans)!=2 or len({p['goal_id'] for p in plans})!=2 or any(not stop<p['request_ns']<=p['result_ns'] for p in plans):
        return out | {'reason':'invalid post-motion action timing'}
    ref=nearest(truth,stop); end=max(p['result_ns'] for p in plans)
    if ref is None or nearest(truth,end) is None:
        return out | {'reason':'missing post-motion truth coverage'}
    samples=[r for r in truth if stop<=stamp(r)<=end]
    if not samples or any(stamp(b)-stamp(a)>200_000_000 for a,b in zip(samples,samples[1:])):
        return out | {'reason':'inadequate post-motion truth coverage'}
    drift=max(error(planar(ref,truth=True),planar(r,truth=True))[0] for r in samples)
    return out | {'passed':drift<=.1,'post_stop_displacement_m':drift,'plans':plans,
                  'confirmatory':False,'reason':None if drift<=.1 else 'robot did not remain stopped'}


def main():
    parser=argparse.ArgumentParser(description=__doc__); parser.add_argument('--trial',type=Path,required=True); parser.add_argument('--require-live-stop',action='store_true')
    args=parser.parse_args(); t=args.trial
    try:
        read=lambda file:json.loads((t/file).read_text())
        motion=read('motion_receipt.json')
        moving=read('moving_report.json')
        # A refused movement deliberately has no planner report; preserve the
        # upstream gate decision and still report independent stop evidence.
        if moving.get('passed') is not True or motion.get('status')!='completed':
            result={'passed':False,'motion_authorized':False,'reason':'moving recovery failed; planner intentionally not required',
                    'motion_status':motion.get('status'),'moving_reason':moving.get('reason')}
        else:
            result=evaluate(motion,moving,read('tf_planner_report.json'),rows(t/'evaluation_only/truth.csv'))
        if args.require_live_stop:
            stop=read('live_stop_report.json')
            stop_valid=(stop.get('confirmed') is True and stop.get('stop_ns')==motion.get('stop_ns') and stop.get('motion_authorized') is False)
            result['live_stop_confirmed']=stop_valid
            if not stop_valid:
                result.update(passed=False,live_stop_reason='missing or invalid live stop evidence')
    except (OSError,ValueError,TypeError,KeyError) as exc:
        result={'passed':False,'motion_authorized':False,'reason':str(exc)}
    (t/'post_motion_replan_report.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))
    raise SystemExit(0 if result['passed'] else 1)


if __name__=='__main__': main()
