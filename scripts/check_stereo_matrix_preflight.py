"""Strict development-only audit of reconstructed stereo pairs."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import yaml

from scripts.audit_preinjection_pair import audit
from scripts.audit_development_targets import audit_runs
from shield_vio.datasets.splits import load_paper_split

HORIZONS = (0.5, 1.0, 2.0, 3.0, 5.0)
NOISE = "imu_noise_severity_0.6_start_60.0_duration_20.0"


def assess(root: Path, registry_path: Path, split_path: Path, failure_path: Path) -> dict:
    registry = yaml.safe_load(registry_path.read_text())["sequences"]
    split = load_paper_split(split_path)
    allowed = {i.sequence: p for p in ("train", "calibration", "validation")
               for i in split.partition(p) if i.dataset == "euroc"}
    if not registry or any(allowed.get(s) != row["split"] for s, row in registry.items()):
        raise ValueError("registry must match registered development splits")
    expected = {f"openvins-stereo-{s}" for s in registry}
    unexpected = sorted(p.name for p in root.iterdir() if p.name not in expected)
    missing, invalid, pairs, roots = [], [], {}, []
    for sequence, row in sorted(registry.items()):
        base = root / f"openvins-stereo-{sequence}"
        if not base.is_dir():
            missing.append(sequence)
            continue
        clean, noise = (base / k / "canonical_v3" for k in ("clean", "noise"))
        try:
            bag = json.loads((base / "clean_bag_receipt.json").read_text())
            if (bag.get("schema_version") != "SHIELD_VIO_ASL_ROS1_SENSOR_REPLAY_V1"
                    or bag.get("confirmatory") is not False
                    or bag.get("ground_truth_in_bag") is not False
                    or bag.get("timestamp_policy") !=
                    "bag time equals sensor header time; original recorder arrival times unavailable"):
                raise ValueError("expected reconstructed sensor-only bag provenance")
            for path, condition, seed in ((clean, "clean", 0), (noise, NOISE, 42)):
                m = json.loads((path / "manifest.json").read_text())
                identity = (m["dataset"], m["sequence"], m["estimator"], m["split"],
                            m["degradation_condition"], m["seed"])
                if identity != ("euroc", sequence, "openvins", row["split"], condition, seed):
                    raise ValueError("unexpected run identity")
                if m.get("evidence_level") != "PUBLIC_DATASET_DEVELOPMENT":
                    raise ValueError("expected real development evidence")
            audits = [audit(clean, noise, base / "degradation_receipt.json",
                            split_path, failure_path, h) for h in HORIZONS]
            pairs[sequence] = audits
            roots.extend((clean, noise))
        except (ValueError, KeyError, TypeError, OSError) as exc:
            invalid.append({"sequence": sequence, "reason": str(exc)})
    targets = audit_runs(roots) if roots else {"runs": [], "by_split": {}}
    blockers = []
    if missing or invalid or unexpected:
        blockers.append("missing, invalid or unexpected pairs")
    for p in ("train", "calibration", "validation"):
        for h in HORIZONS:
            counts = targets["by_split"].get(p, {}).get(str(h), {})
            if not counts.get("both_classes_present"):
                blockers.append(f"{p}/{h}s: both classes required")
    for sequence, audits in pairs.items():
        for a in audits:
            if (a["unmatched_clean_preinjection_samples"] or a["unmatched_degraded_preinjection_samples"]
                    or a["rows_with_feature_difference"] or a["eligibility_disagreements"]
                    or a["label_disagreements"] or not a["jointly_eligible_preinjection_targets"]
                    or a["clean_event_onsets_s"] or
                    any(t <= 0 for t in a["degraded_event_onsets_s"])):
                blockers.append(f"{sequence}/{a['horizon_seconds']}s: review paired consistency or event timing")
    return {"schema_version": "SHIELD_VIO_STEREO_MATRIX_PREFLIGHT_V1",
            "expected_pairs": len(registry), "valid_pairs": len(pairs),
            "missing_sequences": missing, "invalid_pairs": invalid, "unexpected_entries": unexpected,
            "paired_audits": pairs, "targets": targets, "blockers": blockers,
            "minimum_data_checks_pass": not blockers, "training_authorized": False,
            "confirmatory": False, "test_partition_loaded": False,
            "claim_boundary": "Development review only; correlated windows, event diversity, intervention confounding and source identity require separate review."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--registry", type=Path, default=Path("configs/paper/euroc_development_sources.yaml"))
    parser.add_argument("--split", type=Path, default=Path("configs/paper/public_dataset_splits.yaml"))
    parser.add_argument("--failure", type=Path, default=Path("configs/paper/failure_primary_v3.yaml"))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = assess(args.root, args.registry, args.split, args.failure)
    args.output.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({k: v for k, v in report.items() if k not in ("paired_audits", "targets")}, indent=2))


if __name__ == "__main__":
    main()
