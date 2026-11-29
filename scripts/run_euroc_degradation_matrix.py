#!/usr/bin/env python3
"""Execute a small development matrix with a single clean control per sequence."""
from __future__ import annotations

import argparse
import itertools
import json
import math
from pathlib import Path
import subprocess
import sys

from scripts.audit_development_targets import audit_runs
from shield_vio.datasets.euroc_degradation import SUPPORTED_IMU_KINDS, materialize_degraded_sequence
from shield_vio.datasets.splits import load_paper_split
from shield_vio.simulation.degradation import DegradationSpec


def plan_conditions(kinds, severities, seeds, start_s, duration_s):
    if not all(math.isfinite(v) for v in (start_s, duration_s, *severities)):
        raise ValueError("nonfinite episode parameter")
    if not kinds or not severities or not seeds:
        raise ValueError("empty experiment dimension")
    if any(k not in SUPPORTED_IMU_KINDS for k in kinds):
        raise ValueError("unsupported degradation kind")
    if any(s <= 0 or s > 1 for s in severities) or any(s < 0 for s in seeds):
        raise ValueError("invalid severity or seed")
    if start_s < 0 or duration_s <= 0:
        raise ValueError("invalid episode interval")
    if any(len(set(v)) != len(v) for v in (kinds, severities, seeds)):
        raise ValueError("duplicate experiment parameter")
    # Deterministic bias/scale/axis perturbations do not depend on seed.
    return [
        (f"{k}_severity_{s!r}_start_{start_s!r}_duration_{duration_s!r}", DegradationSpec(k, start_s, duration_s, s, seed))
        for k, s in itertools.product(kinds, severities)
        for seed in (seeds if k == "imu_noise" else [0])
    ]


def execute_matrix(source, output, split, conditions, split_config, failure_config):
    source, output = source.resolve(), output.resolve()
    if split not in ("train", "calibration", "validation"):
        raise ValueError("development splits only")
    sequence = source.name
    load_paper_split(split_config).assert_run_membership("euroc", sequence, split)
    if output.exists() or output.is_relative_to(source):
        raise ValueError("output must be new and outside source")
    output.mkdir(parents=True)
    roots = []
    records = []
    for condition, spec in [("clean", None), *conditions]:
        seed = 0 if spec is None else spec.seed
        job = output / condition / f"seed_{seed}"
        root = source
        receipt = None
        if spec is not None:
            root = job / "sensor_data" / sequence
            receipt = materialize_degraded_sequence(source, root, spec)
        estimator = job / "estimator"
        canonical = job / "canonical"
        subprocess.run([sys.executable, "scripts/run_euroc.py", str(root),
                        "--output", str(estimator), "--stereo-pnp"], check=True)
        subprocess.run([sys.executable, "scripts/build_public_v2_canonical.py",
                        "--run-dir", str(estimator), "--sequence-root", str(root),
                        "--output", str(canonical), "--dataset", "euroc",
                        "--sequence", sequence, "--estimator", "internal_eskf",
                        "--split", split, "--split-config", str(split_config),
                        "--failure-config", str(failure_config),
                        "--degradation-condition", condition, "--seed", str(seed)], check=True)
        roots.append(canonical)
        records.append({"condition": condition, "seed": seed, "canonical": str(canonical),
                        "receipt": receipt})
        (output / "completed_runs.json").write_text(json.dumps(records, indent=2) + "\n")
    result = audit_runs(roots)
    (output / "target_audit.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--split", choices=("train", "calibration", "validation"), required=True)
    parser.add_argument("--kinds", nargs="+", choices=sorted(SUPPORTED_IMU_KINDS), required=True)
    parser.add_argument("--severities", nargs="+", type=float, required=True)
    parser.add_argument("--seeds", nargs="+", type=int, default=[0])
    parser.add_argument("--start-s", type=float, required=True)
    parser.add_argument("--duration-s", type=float, required=True)
    parser.add_argument("--split-config", type=Path, default=Path("configs/paper/public_dataset_splits.yaml"))
    parser.add_argument("--failure-config", type=Path, default=Path("configs/paper/failure_primary_v2.yaml"))
    args = parser.parse_args()
    conditions = plan_conditions(args.kinds, args.severities, args.seeds, args.start_s, args.duration_s)
    execute_matrix(args.source, args.output, args.split, conditions, args.split_config, args.failure_config)


if __name__ == "__main__":
    main()
