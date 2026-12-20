"""Offline replay of a successful moving trial into continuous estimated odom.

No TF is actually broadcast; simulation truth is not consumed in this replay.
"""
import argparse
import csv
import json
import math
from pathlib import Path
from scripts.evaluate_moving_vio_handoff import gate, stamp
from scripts.evaluate_saved_map_relocalization import nearest, planar, rows
from shield_vio.ros2.recovery_contract import EpochTransfer, compose, distance


def replay(graph,events,maps,prior,fresh,receipt):
    if receipt['status']!='completed': raise ValueError('motion was not completed')
    cut=receipt['start_ns']
    before=lambda seq:[r for r in seq if stamp(r)<cut]
    g=gate(graph,before(events),before(maps),prior,before(fresh))
    if g is None or g['anchor_ns']!=receipt['anchor_ns'] or len(receipt['map_from_vio'])!=3 or distance(g['map_from_vio'],receipt['map_from_vio'])[0]>1e-8 or distance(g['map_from_vio'],receipt['map_from_vio'])[1]>1e-8:
        raise ValueError('causal gate not reproduced')
    last=prior[-1]; anchor=nearest(fresh,g['anchor_ns'])
    pre_candidates=[r for r in maps if r['frame_id']=='map' and 0<=stamp(last)-stamp(r)<=1_500_000_000]
    premap=max(pre_candidates,key=stamp) if pre_candidates else None
    newmap=next((r for r in maps if r['frame_id']=='map' and stamp(r)==g['anchor_ns']),None)
    if anchor is None or premap is None or newmap is None: raise ValueError('missing seam support')
    # The independent localizer must support a held restart, not hide real motion.
    held=distance(planar(premap),planar(newmap))
    if held[0]>.10 or held[1]>math.radians(5): raise ValueError('independent map moved across restart')
    transfer=EpochTransfer.from_estimates(stamp(last),planar(last),stamp(anchor),planar(anchor),g['map_from_vio'])
    seam=distance(planar(last),transfer.odom_pose(stamp(anchor),planar(anchor)))
    if seam[0]>1e-8 or seam[1]>1e-8: raise ValueError('odom seam discontinuity')
    trace=[]; errors=[]; gaps=[]; previous_stamp=None
    for r in fresh:
        t=stamp(r)
        if t<transfer.anchor_stamp: continue
        odom=transfer.odom_pose(t,planar(r)); mapped=compose(transfer.map_from_odom,odom)
        if previous_stamp is not None:
            if t<=previous_stamp: raise ValueError('nonmonotonic new epoch')
            gaps.append(t-previous_stamp)
        previous_stamp=t
        eq=distance(mapped,compose(g['map_from_vio'],planar(r)))
        if max(eq)>1e-8: raise ValueError('map/odom composition mismatch')
        trace.append((t,*odom,*mapped))
    for m in maps:
        t=stamp(m)
        if not cut<=t<=receipt['stop_ns'] or m['frame_id']!='map': continue
        r=nearest(fresh,t)
        if r is not None and stamp(r)>=transfer.anchor_stamp:
            errors.append(distance(compose(transfer.map_from_odom,transfer.odom_pose(stamp(r),planar(r))),planar(m)))
    if not gaps or not errors: raise ValueError('no post-transfer odometry/map support')
    report={'passed':len(errors)>=3 and max(gaps)<=500_000_000 and all(p<=.15 and a<=math.radians(10) for p,a in errors),
            'confirmatory':False,'tf_broadcast':False,'motion_authorized':False,'truth_used':False,
            'seam_position_jump_m':seam[0],'seam_yaw_jump_deg':math.degrees(seam[1]),
            'restart_gap_s':(transfer.anchor_stamp-transfer.previous_stamp)/1e9,
            'pre_restart_map_age_s':(stamp(last)-stamp(premap))/1e9,'independent_map_seam_displacement_m':held[0],'independent_map_seam_yaw_deg':math.degrees(held[1]),
            'post_transfer_max_sample_gap_s':max(gaps)/1e9,'moving_map_pairs':len(errors),
            'max_moving_map_disagreement_m':max(p for p,a in errors),'max_moving_yaw_disagreement_deg':math.degrees(max(a for p,a in errors)),
            'odom_from_fresh':transfer.odom_from_fresh,'map_from_odom':transfer.map_from_odom}
    return report,trace


def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--source',type=Path,required=True); p.add_argument('--trial',type=Path,required=True); p.add_argument('--output',type=Path,required=True)
    a=p.parse_args(); t=a.trial; a.output.mkdir(parents=True,exist_ok=True)
    try:
        if not json.loads((t/'moving_report.json').read_text())['passed']: raise ValueError('moving experiment failed')
        report,trace=replay(rows(a.source/'slam/optimized_graph.csv'),rows(t/'events.csv'),rows(t/'poses.csv'),rows(t/'prior_vio.csv'),rows(t/'fresh_vio.csv'),json.loads((t/'motion_receipt.json').read_text()))
        with (a.output/'continuous_odom.csv').open('w',newline='') as f:
            w=csv.writer(f); w.writerow(['timestamp_ns','odom_x','odom_y','odom_yaw','map_x','map_y','map_yaw']); w.writerows(trace)
    except (OSError,ValueError,TypeError,KeyError) as exc:
        report={'passed':False,'reason':str(exc)}
    (a.output/'continuity_report.json').write_text(json.dumps(report,indent=2)+'\n'); print(json.dumps(report,indent=2)); raise SystemExit(0 if report['passed'] else 1)


if __name__=='__main__': main()
