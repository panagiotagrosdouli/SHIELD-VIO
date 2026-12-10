"""Strict new development stereo acquisition check; no estimator or fitting."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import yaml

from scripts.audit_stereo_source_receipts import REGISTRY, SPLIT, audit_one, sha
from shield_vio.datasets.splits import load_paper_split

REMAINING = ("V1_01_easy", "MH_03_medium", "V1_02_medium", "V2_01_easy", "V2_02_medium")


def verify(root: Path, sequence: str) -> dict:
    if sequence not in REMAINING:
        raise ValueError("not a registered remaining development sequence")
    registry = yaml.safe_load(REGISTRY.read_text())
    entry = registry["sequences"][sequence]
    if entry["split"] not in ("train", "calibration", "validation"):
        raise ValueError("development source required")
    load_paper_split(SPLIT).assert_run_membership("euroc", sequence, entry["split"])
    result = audit_one(root, sequence, entry, registry["openvins_revision"])
    if result["historical_cam1_checksum_status"] != "predeclared_verified":
        raise ValueError("new acquisition must verify cam1 against predeclared hash")
    bag = json.loads((root / "clean_bag_receipt.json").read_text())
    if (bag["camera_pairs"] <= 0 or bag["imu_samples"] <= 0
            or bag["last_imu_ns"] - bag["first_imu_ns"] < 80_000_000_000):
        raise ValueError("invalid stereo or IMU support")
    return {**result, "registry_sha256": sha(REGISTRY),
            "camera_pairs": bag["camera_pairs"], "imu_samples": bag["imu_samples"],
            "stereo_pairing": bag["stereo_pairing"], "new_source_verified": True,
            "confirmatory": False, "training_authorized": False, "test_partition_loaded": False}


def aggregate(root: Path) -> dict:
    rows, blocked = [], []
    expected = {f"stereo-source-verification-{s}" for s in REMAINING}
    unexpected = sorted(p.name for p in root.iterdir() if p.name not in expected)
    for sequence in REMAINING:
        base = root / f"stereo-source-verification-{sequence}"
        try:
            actual = verify(base, sequence)
            recorded = json.loads((base / "verification.json").read_text())
            if actual != recorded:
                raise ValueError("verification record mismatch")
            rows.append(actual)
        except (ValueError, KeyError, TypeError, OSError) as exc:
            blocked.append({"sequence": sequence, "reason": str(exc)})
    return {"expected_sources": len(REMAINING), "verified_sources": len(rows),
            "sources": rows, "blocked": blocked, "unexpected_entries": unexpected,
            "all_remaining_verified": not blocked and not unexpected,
            "confirmatory": False, "training_authorized": False, "test_partition_loaded": False,
            "claim_boundary": "Five new fallback acquisitions only. MH_02 was separately verified in run 48644992321. No estimator replay, training or ETH archive identity."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--sequence")
    parser.add_argument("--aggregate", action="store_true")
    args = parser.parse_args()
    if args.aggregate == bool(args.sequence):
        parser.error("select either --aggregate or --sequence")
    report = aggregate(args.root) if args.aggregate else verify(args.root, args.sequence)
    args.output.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))
    if args.aggregate and not report["all_remaining_verified"]:
        raise SystemExit("remaining source verification blocked")


if __name__ == "__main__":
    main()
