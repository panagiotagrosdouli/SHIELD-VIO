"""Fail-closed aggregation of independently launched, stationary planner probes."""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path

SCENARIOS = {'near': (.65, 0., 0.), 'far': (1.1, 0., 0.), 'turned': (.8, .35, math.pi / 2)}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text())


def score_case(case, scenario, map_hash, world_hash):
    result = {'passed': False, 'motion_authorized': False}
    try:
        if int((case / 'runner_exit.txt').read_text()) != 0:
            raise ValueError('scenario runner failed')
        receipt = read(case / 'receipt.json')
        if (receipt['scenario'] != scenario or
                tuple(receipt[key] for key in ('spawn_x_m', 'spawn_y_m', 'spawn_yaw_rad')) != SCENARIOS[scenario] or
                receipt['source_map_sha256'] != map_hash or receipt['source_world_sha256'] != world_hash or
                receipt['spawn_provided_to_estimator'] is not False or receipt['motion_authorized'] is not False):
            raise ValueError('scenario provenance mismatch')
        planner = read(case / 'tf_planner_report.json')
        handoff = read(case / 'handoff_report.json')
        if (planner['passed'] is not True or handoff['passed'] is not True or
                planner['motion_authorized'] is not False or handoff['motion_authorized'] is not False or
                planner['truth_used'] is not False or handoff['alignment_uses_truth'] is not False):
            raise ValueError('planner or independent handoff gate failed')
        plans = planner['plans']
        if len(plans) != 2 or len({p['goal_id'] for p in plans}) != 2:
            raise ValueError('missing distinct successful actions')
        for i, plan in enumerate(plans, 1):
            values = [plan[k] for k in ('start_error_m', 'endpoint_error_m', 'path_length_m')]
            with (case / f'nav2_path_{i}.csv').open() as stream:
                points = [(float(r['x_m']), float(r['y_m'])) for r in csv.DictReader(stream)]
            length = sum(math.dist(a, b) for a, b in zip(points, points[1:]))
            if (not all(math.isfinite(v) for v in values) or
                    not 0 <= values[0] <= .25 or not 0 <= values[1] <= .25 or values[2] < .1 or
                    plan['poses'] < 2 or len(points) != plan['poses'] or
                    not all(math.isfinite(v) for point in points for v in point) or
                    not math.isclose(length, values[2], abs_tol=1e-8)):
                raise ValueError('invalid path evidence')
        return result | {'passed': True, 'plans': plans, 'live_tf_samples': planner['live_tf_samples'],
                         'max_truth_position_error_m': handoff['max_truth_position_error_m'],
                         'max_truth_yaw_error_deg': handoff['max_truth_yaw_error_deg']}
    except (OSError, ValueError, TypeError, KeyError) as exc:
        return result | {'reason': str(exc)}


def summarize(root, source):
    map_hash, world_hash = digest(source / 'map.db'), digest(source / 'world.sdf')
    cases = {s: score_case(root / s, s, map_hash, world_hash) for s in SCENARIOS}
    return {'passed': all(c['passed'] for c in cases.values()),
            'scenario_pass_count': sum(c['passed'] for c in cases.values()),
            'stationary_planner_only': True, 'confirmatory': False, 'motion_authorized': False,
            'source_map_sha256': map_hash, 'source_world_sha256': world_hash, 'cases': cases}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--source', type=Path, required=True)
    args = parser.parse_args()
    report = summarize(args.root, args.source)
    (args.root / 'comparison.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report['passed'] else 1)


if __name__ == '__main__':
    main()
