#!/usr/bin/env python3
"""Run paired clean/degraded EuRoC development experiments and canonical V2 export."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys

from shield_vio.datasets.euroc_degradation import (
    SUPPORTED_IMU_KINDS,
    materialize_degraded_sequence,
)
from shield_vio.datasets.splits import load_paper_split
from shield_vio.simulation.degradation import DegradationSpec


def run_pair(source: Path, output: Path, spec: DegradationSpec, split: str,
             *, split_config: Path, failure_config: Path) -> dict:
    """Keep original sequence identity and pass the actual sensor root to both stages."""
    if split not in ("train", "calibration", "validation"):
        raise ValueError("development splits only")
    if spec.severity <= 0:
        raise ValueError("paired degradation requires positive severity")
    source = source.resolve()
    output = output.resolve()
    if output.exists() or output.is_relative_to(source):
        raise ValueError("output must be new and outside source")
    sequence = source.name
    load_paper_split(split_config).assert_run_membership("euroc", sequence, split)
    output.mkdir(parents=True)
    degraded = output / "sensor_data" / sequence
    receipt = materialize_degraded_sequence(source, degraded, spec)
    conditions = [("clean", source), (spec.kind, degraded)]
    runs = []
    for condition, root in conditions:
        run_dir = output / condition / "estimator"
        canonical = output / condition / "canonical"
        subprocess.run([
            sys.executable, "scripts/run_euroc.py", str(root),
            "--output", str(run_dir), "--stereo-pnp",
        ], check=True)
        subprocess.run([
            sys.executable, "scripts/build_public_v2_canonical.py",
            "--run-dir", str(run_dir), "--sequence-root", str(root),
            "--output", str(canonical), "--dataset", "euroc",
            "--sequence", sequence, "--estimator", "internal_eskf",
            "--split", split, "--split-config", str(split_config),
            "--failure-config", str(failure_config),
            "--degradation-condition", condition, "--seed", str(spec.seed),
        ], check=True)
        runs.append({
            "condition": condition,
            "sequence": sequence,
            "sensor_root": str(root),
            "estimator_dir": str(run_dir),
            "canonical_dir": str(canonical),
            "metrics": json.loads((run_dir / "metrics.json").read_text()),
        })
    manifest = {
        "evidence_level": "PUBLIC_DATASET_DEVELOPMENT",
        "confirmatory": False,
        "test_partition_loaded": False,
        "split": split,
        "sequence": sequence,
        "seed": spec.seed,
        "degradation_receipt": receipt,
        "runs": runs,
        "claim_boundary": "One paired development replay; not independent evidence across seeds or sequences.",
    }
    (output / "pair_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--split", choices=("train", "calibration", "validation"), required=True)
    parser.add_argument("--split-config", type=Path, default=Path("configs/paper/public_dataset_splits.yaml"))
    parser.add_argument("--failure-config", type=Path, default=Path("configs/paper/failure_primary_v2.yaml"))
    parser.add_argument("--kind", choices=sorted(SUPPORTED_IMU_KINDS), required=True)
    parser.add_argument("--start-s", type=float, required=True)
    parser.add_argument("--duration-s", type=float, required=True)
    parser.add_argument("--severity", type=float, required=True)
    parser.add_argument("--seed", type=int, default=0)
    args = parser.parse_args()
    spec = DegradationSpec(args.kind, args.start_s, args.duration_s, args.severity, args.seed)
    print(json.dumps(run_pair(args.source, args.output, spec, args.split,
                              split_config=args.split_config, failure_config=args.failure_config), indent=2))


if __name__ == "__main__":
    main()
