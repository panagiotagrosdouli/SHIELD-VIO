"""Validate and enumerate a development-only stereo perturbation design; no replay or fitting."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import yaml

from shield_vio.datasets.splits import load_paper_split
from shield_vio.datasets.euroc_degradation import SUPPORTED_IMU_KINDS
from shield_vio.simulation.degradation import DegradationSpec


def plan(path: Path) -> dict:
    cfg = yaml.safe_load(path.read_text())
    if (cfg["schema_version"] != "SHIELD_VIO_STEREO_DIVERSITY_PLAN_V1"
            or cfg["confirmatory"] is not False or cfg["training_authorized"] is not False
            or cfg["dataset"] != "euroc" or cfg["estimator"] != "openvins"
            or cfg["clock"] != "seconds_since_first_imu_sample"):
        raise ValueError("development-only stereo design required")
    split = load_paper_split(Path(cfg["split_config"]))
    registry = yaml.safe_load(Path(cfg["source_registry"]).read_text())["sequences"]
    roles = ("train", "calibration", "validation")
    if set(cfg["sequences"]) != set(roles):
        raise ValueError("development partitions only")
    assigned = {}
    for role in roles:
        for sequence in cfg["sequences"][role]:
            if (sequence in assigned or sequence not in registry
                    or registry[sequence]["split"] != role
                    or split.split_for("euroc", sequence) != role):
                raise ValueError("invalid or duplicate sequence assignment")
            assigned[sequence] = role
    if set(assigned) != set(registry):
        raise ValueError("exact registered stereo sequences required")
    tail = cfg["minimum_post_episode_seconds"]
    if not math.isfinite(tail) or tail < 5:
        raise ValueError("minimum five-second post-episode margin required")
    ids, identities, episodes = set(), set(), []
    for row in cfg["episodes"]:
        spec = DegradationSpec(row["kind"], row["start_s"], row["duration_s"], row["severity"], row["seed"])
        if (spec.kind not in SUPPORTED_IMU_KINDS or not isinstance(spec.seed, int)
                or spec.seed < 0 or not all(math.isfinite(v) for v in (spec.start_s, spec.duration_s, spec.severity))
                or spec.severity <= 0 or spec.start_s < 25 or spec.end_s + tail > 80):
            raise ValueError("invalid episode or insufficient prefix/tail margin")
        if spec.kind != "imu_noise" and spec.seed != 0:
            raise ValueError("deterministic conditions must not masquerade as seed replicates")
        key = (spec.kind, spec.start_s, spec.duration_s, spec.severity, spec.seed)
        if row["id"] in ids or key in identities:
            raise ValueError("duplicate condition")
        ids.add(row["id"])
        identities.add(key)
        episodes.append({"id": row["id"], **spec.manifest()})
    if len({e["kind"] for e in episodes}) < 2:
        raise ValueError("multiple perturbation kinds required")
    runs = [{"sequence": s, "split": role, "episode": e} for s, role in assigned.items() for e in episodes]
    return {"schema_version": cfg["schema_version"], "status": cfg["status"],
            "sequence_count": len(assigned), "conditions_per_sequence": len(episodes),
            "planned_new_runs": len(runs), "runs": runs, "confirmatory": False,
            "training_authorized": False, "test_partition_loaded": False,
            "claim_boundary": cfg["claim_boundary"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("configs/paper/stereo_diversity_plan.yaml"))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = plan(args.config)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({k: v for k, v in result.items() if k != "runs"}, indent=2))


if __name__ == "__main__":
    main()
