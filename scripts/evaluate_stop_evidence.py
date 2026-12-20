"""Score independent stereo stop evidence on archived Gazebo data; truth offline."""
import argparse
import json
from pathlib import Path
from scripts.evaluate_saved_map_relocalization import planar, rows
from scripts.evaluate_saved_map_vio_handoff import error
from shield_vio.ros2.stop_evidence import estimate_stop


def evaluate(trial):
    receipt=json.loads((trial/'motion_receipt.json').read_text())
    stop=receipt.get('stop_ns')
    if not isinstance(stop,int):
        return {'diagnostic_only':True,'motion_authorized':False,'reason':'no recorded stop'}
    end=stop+2_000_000_000
    result=estimate_stop(rows(trial/'stereo_odom.csv'),rows(trial/'motion_commands.csv'),stop,end)
    truth=[r for r in rows(trial/'evaluation_only/truth.csv') if stop<=int(r['timestamp_ns'])<=end]
    report={'diagnostic_only':True,'motion_authorized':False,'truth_evaluation_only':True,
            'trial_status':receipt.get('status'),'independent_stop':result}
    if truth:
        stamps=[int(r['timestamp_ns']) for r in truth]
        if stamps[0]-stop<=200_000_000 and end-stamps[-1]<=200_000_000 and all(0<b-a<=200_000_000 for a,b in zip(stamps,stamps[1:])):
            poses=[planar(r,truth=True) for r in truth]
            pairs=[error(a,b) for i,a in enumerate(poses) for b in poses[i+1:]]
            if pairs:
                report.update(truth_max_position_range_m=max(p[0] for p in pairs),truth_max_yaw_range_deg=max(p[1] for p in pairs),truth_samples=len(truth))
    return report


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--trial',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    a=parser.parse_args()
    report=evaluate(a.trial)
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))


if __name__=='__main__': main()
