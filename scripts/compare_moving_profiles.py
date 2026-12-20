"""Compare three archived, non-confirmatory Gazebo recovery pilots offline."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import re

from scripts.diagnose_moving_recovery import diagnostics, index, nearest_at
from scripts.evaluate_saved_map_relocalization import planar, rows
from scripts.evaluate_saved_map_vio_handoff import alignment

PROFILES = (
    ('original', '50624305472', 0.5),
    ('strict_disparity', '50625894559', 0.02),
    ('bootstrap_only', '50626517760', 0.5),
)
CONTEXT_KEYS = ('source_map_sha256', 'source_world_sha256', 'scenario',
                'spawn_x_m', 'spawn_y_m', 'spawn_yaw_rad', 'frontend',
                'spawn_provided_to_estimator')


def read_json(path):
    return json.loads(path.read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def context(receipt):
    return {key: receipt[key] for key in CONTEXT_KEYS}


def verify_context(receipts, source_hash):
    common = context(receipts[0])
    if common['source_map_sha256'] != source_hash:
        raise ValueError('source map hash mismatch')
    if any(context(receipt) != common for receipt in receipts[1:]):
        raise ValueError('trial context mismatch')
    return common


def verify_profile(trial, profile, expected_px):
    config = trial / 'openvins/config'
    prior = config / 'estimator_config.yaml'
    fresh = config / 'fresh_estimator_config.yaml'
    receipt_file = config / 'fresh_zupt_receipt.json'
    if profile == 'original':
        if receipt_file.exists():
            raise ValueError('unexpected fresh configuration receipt for original')
        fresh = prior
    else:
        receipt = read_json(receipt_file)
        if (receipt['profile'] != profile or
                receipt['fresh_disparity_px'] != expected_px or
                receipt['prior_config_sha256'] != sha(prior) or
                receipt['fresh_config_sha256'] != sha(fresh)):
            raise ValueError('fresh configuration receipt mismatch')
    configuration = fresh.read_text()
    match = re.search(r'^zupt_max_disparity:\s*([0-9.]+)', configuration, re.M)
    if not match or float(match[1]) != expected_px:
        raise ValueError('unexpected disparity threshold')
    return sha(fresh)


def compare(trials, source):
    receipts = [read_json(trial / 'receipt.json') for trial in trials]
    common = verify_context(receipts, sha(source / 'map.db'))
    graph = rows(source / 'slam/optimized_graph.csv')
    anchor = min((r for r in graph if r['timestamp_ns']), key=lambda r: int(r['timestamp_ns']))
    ref = nearest_at(index(rows(source / 'evaluation_only/truth.csv')), int(anchor['timestamp_ns']))
    if ref is None:
        raise ValueError('missing source mapping truth anchor')
    world_from_map = alignment(planar(anchor), planar(ref, truth=True))
    records = []
    for trial, (profile, run_id, disparity) in zip(trials, PROFILES, strict=True):
        config_hash = verify_profile(trial, profile, disparity)
        gate = read_json(trial / 'moving_report.json')
        if type(gate['passed']) is not bool:
            raise ValueError('missing boolean pilot verdict')
        result, _ = diagnostics(
            read_json(trial / 'motion_receipt.json'), rows(trial / 'fresh_vio.csv'),
            rows(trial / 'poses.csv'), rows(trial / 'evaluation_only/truth.csv'),
            rows(trial / 'motion_commands.csv'), (trial / 'fresh_openvins.log').read_text(errors='replace'),
            world_from_map,
        )
        required = ('motion_duration_s', 'truth_displacement_m', 'vio_displacement_m',
                    'vio_translation_ratio', 'max_map_vio_residual_m',
                    'max_map_truth_error_m', 'max_vio_truth_error_m')
        if any(key not in result for key in required):
            raise ValueError(f'incomplete diagnostic for {profile}')
        records.append(dict(profile=profile, run_id=run_id, disparity_px=disparity,
                            config_sha256=config_hash, pilot_passed=gate['passed'],
                            pilot_reason=gate.get('reason'), **result))
    return dict(diagnostic_only=True, confirmatory=False, truth_evaluation_only=True,
                context=common, pilot_pass_count=sum(r['pilot_passed'] for r in records),
                limitation='One aborted trial per profile; unequal observation windows; no causal or statistical inference.',
                profiles=records)


def write_outputs(report, output):
    output.mkdir(parents=True, exist_ok=True)
    (output / 'comparison.json').write_text(json.dumps(report, indent=2) + '\n')
    fields = ['profile', 'run_id', 'pilot_passed', 'motion_status', 'disparity_px',
              'motion_duration_s', 'truth_displacement_m', 'vio_displacement_m',
              'vio_translation_ratio', 'max_map_vio_residual_m', 'max_map_truth_error_m',
              'max_vio_truth_error_m', 'samples', 'zupt_accepted_log_count']
    records = report['profiles']
    with (output / 'comparison.csv').open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, extrasaction='ignore')
        writer.writeheader()
        writer.writerows(records)
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig, axes = plt.subplots(1, 3, figsize=(12, 4), layout='constrained')
    names = ['Original', 'Strict', 'Bootstrap']
    for ax, key, label, reference in (
        (axes[0], 'motion_duration_s', 'Observed motion (s)', None),
        (axes[1], 'vio_translation_ratio', 'VIO / truth displacement', 1.0),
        (axes[2], 'max_map_vio_residual_m', 'Max map–VIO residual (m)', 0.15),
    ):
        bars = ax.bar(names, [r[key] for r in records], color=['#687687', '#3581ae', '#36a38c'])
        ax.bar_label(bars, fmt='%.3f', padding=3)
        ax.margins(y=.2)
        ax.set_ylabel(label)
        ax.grid(axis='y', alpha=.2)
        if reference is not None:
            ax.axhline(reference, color='crimson', linestyle='--')
    fig.suptitle(f"Archived Gazebo pilots — {report['pilot_pass_count']}/3 gates passed; unequal motion windows")
    fig.savefig(output / 'comparison.png', dpi=180)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('original', 'strict', 'bootstrap', 'source', 'output'):
        parser.add_argument('--' + name, type=Path, required=True)
    args = parser.parse_args()
    report = compare([args.original, args.strict, args.bootstrap], args.source)
    write_outputs(report, args.output)
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
