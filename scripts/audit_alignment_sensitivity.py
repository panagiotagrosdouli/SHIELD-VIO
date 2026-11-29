"""Compare global and fixed-prefix failure timing; never export training targets."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from shield_vio.datasets.euroc import read_imu_samples
from shield_vio.evaluation.failure_definition import load_failure_definition
from shield_vio.evaluation.primary_failure_targets import build_primary_failure_targets
from shield_vio.evaluation.primary_observables import build_primary_observables


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-dir", type=Path, required=True)
    parser.add_argument("--sequence-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--prefix-end-s", type=float, default=60.0)
    parser.add_argument("--injection-start-s", type=float, default=80.0)
    args = parser.parse_args()
    if not 0 < args.prefix_end_s < args.injection_start_s:
        parser.error("prefix cutoff must precede injection")
    origin = read_imu_samples(args.sequence_root)[0].timestamp_ns
    cutoff = origin + round(args.prefix_end_s * 1e9)
    definition = load_failure_definition("configs/paper/failure_primary_v2.yaml")
    report = {"schema_version": "SHIELD_VIO_ALIGNMENT_DIAGNOSTIC_V1",
              "confirmatory": False, "training_eligible": False,
              "origin_ns": origin, "prefix_end_s": args.prefix_end_s,
              "injection_start_s": args.injection_start_s, "methods": {}}
    for name, end in (("global", None), ("fixed_prefix", cutoff)):
        table = build_primary_observables(args.run_dir, args.sequence_root,
                                          failure_definition=definition,
                                          diagnostic_alignment_end_ns=end)
        result = build_primary_failure_targets(table, definition)
        report["methods"][name] = {
            "events": [{"onset_s": (int(a)-origin)*1e-9,
                        "offset_s": (int(b)-origin)*1e-9}
                       for a, b in zip(result.onsets_ns, result.offsets_ns, strict=True)],
            "horizons": {str(h): {"positive": int(np.sum(t.labels & t.eligible_mask)),
                                 "negative": int(np.sum(~t.labels & t.eligible_mask))}
                         for h, t in result.targets.items()},
        }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
