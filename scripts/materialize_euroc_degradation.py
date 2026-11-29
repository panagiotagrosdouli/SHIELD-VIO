#!/usr/bin/env python3
"""Materialize a development-only EuRoC IMU degradation episode."""
from __future__ import annotations

import argparse
import json

from shield_vio.datasets.euroc_degradation import (
    SUPPORTED_IMU_KINDS,
    materialize_degraded_sequence,
)
from shield_vio.simulation.degradation import DegradationSpec


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source")
    parser.add_argument("--output", required=True)
    parser.add_argument("--kind", choices=sorted(SUPPORTED_IMU_KINDS), required=True)
    parser.add_argument("--start-s", type=float, required=True)
    parser.add_argument("--duration-s", type=float, required=True)
    parser.add_argument("--severity", type=float, required=True)
    parser.add_argument("--seed", type=int, default=0)
    args = parser.parse_args()
    spec = DegradationSpec(args.kind, args.start_s, args.duration_s, args.severity, args.seed)
    print(json.dumps(materialize_degraded_sequence(args.source, args.output, spec), indent=2))


if __name__ == "__main__":
    main()
