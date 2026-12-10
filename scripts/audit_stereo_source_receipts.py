"""Read-only comparison of retained development source receipts to the frozen registry."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import yaml

from shield_vio.datasets.splits import load_paper_split

REGISTRY = Path("configs/paper/euroc_development_sources.yaml")
SPLIT = Path("configs/paper/public_dataset_splits.yaml")
FALLBACK_KIND = "huggingface_aggregate_zip_range"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def audit_one(root: Path, sequence: str, entry: dict, revision: str) -> dict:
    receipt_path = root / "development_acquisition_receipt.json"
    manifest_path = root / "portable_acquisition_manifest.json"
    bag_path = root / "clean_bag_receipt.json"
    receipt, manifest, bag = (
        json.loads(p.read_text()) for p in (receipt_path, manifest_path, bag_path)
    )
    source, conversion = receipt["source"], receipt["conversion_summary"]
    expected = entry["fallback"]
    left, right = expected["expected_subset_sha256"], expected["expected_cam1_subset_sha256"]
    if (receipt["sequence"] != sequence or receipt["split"] != entry["split"]
            or receipt["dataset"] != "euroc"
            or receipt.get("confirmatory") is not False
            or receipt.get("confirmatory_identity") is not False
            or receipt["checksum_status"] != "predeclared_verified"
            or source["kind"] != FALLBACK_KIND or source["url"] != expected["url"]
            or source["subset_sha256"] != left or source["expected_subset_sha256"] != left
            or conversion["source_subset_sha256"] != left
            or conversion["cam1_subset_sha256"] != right
            or conversion["cam1_checksum_status"] not in ("observed_unfrozen", "predeclared_verified")
            or receipt["openvins"]["revision"] != revision
            or manifest["sequence"] != sequence
            or manifest.get("confirmatory_identity") is not False
            or manifest["source"]["kind"] != FALLBACK_KIND
            or manifest["source"]["subset_sha256"] != left
            or manifest["conversion"] != conversion
            or manifest["openvins"]["revision"] != revision
            or receipt["conversion_manifest_sha256"] != sha(manifest_path)
            or bag["source_receipt_sha256"] != sha(receipt_path)
            or bag.get("confirmatory") is not False
            or bag.get("ground_truth_in_bag") is not False):
        raise ValueError("source identity or receipt linkage mismatch")
    if (conversion["cam1_checksum_status"] == "predeclared_verified"
            and conversion.get("expected_cam1_subset_sha256") != right):
        raise ValueError("cam1 verification status disagrees with frozen digest")
    return {"sequence": sequence, "split": entry["split"],
            "cam0_imu_subset_sha256": left, "cam1_subset_sha256": right,
            "historical_cam1_checksum_status": conversion["cam1_checksum_status"],
            "matches_current_registry": True, "receipt_links_verified": True,
            "receipt_sha256": sha(receipt_path), "manifest_sha256": sha(manifest_path),
            "bag_receipt_sha256": sha(bag_path)}


def assess(root: Path, registry_path: Path = REGISTRY, split_path: Path = SPLIT) -> dict:
    registry = yaml.safe_load(registry_path.read_text())
    entries = registry["sequences"]
    split = load_paper_split(split_path)
    if registry.get("confirmatory_identity") is not False or len(entries) != 6:
        raise ValueError("expected six development-only sources")
    for sequence, entry in entries.items():
        if entry["split"] not in ("train", "calibration", "validation"):
            raise ValueError("development sources only")
        split.assert_run_membership("euroc", sequence, entry["split"])
    expected = {f"openvins-stereo-{s}" for s in entries}
    unexpected = sorted(p.name for p in root.iterdir() if p.name not in expected)
    results, blocked = [], []
    for sequence, entry in sorted(entries.items()):
        try:
            results.append(audit_one(root / f"openvins-stereo-{sequence}", sequence, entry,
                                     registry["openvins_revision"]))
        except (ValueError, KeyError, TypeError, OSError) as exc:
            blocked.append({"sequence": sequence, "reason": str(exc)})
    return {"expected_sources": len(entries), "matched_sources": len(results),
            "blocked": blocked, "unexpected_entries": unexpected, "sources": results,
            "receipt_audit_pass": not blocked and not unexpected,
            "registry_sha256": sha(registry_path), "confirmatory": False,
            "training_authorized": False, "test_partition_loaded": False,
            "claim_boundary": "Retained receipt comparison and hash linkage only. No raw image rehash, new acquisition, or ETH archive identity established."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = assess(args.root)
    args.output.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))
    if not report["receipt_audit_pass"]:
        raise SystemExit("Recovered source receipt audit failed")


if __name__ == "__main__":
    main()
