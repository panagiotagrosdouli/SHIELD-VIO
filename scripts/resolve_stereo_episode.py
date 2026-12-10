"""Resolve only registered stereo development episodes and verify receipt links."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path

from scripts.plan_stereo_diversity import plan

CONFIG = Path("configs/paper/stereo_diversity_plan.yaml")
AUDITED_PLAN_BLOB = "cb2741ee6066735545da1208ad8e75502d9bcf9c"
AUDIT_RUN = 48639761539


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def resolve(sequence: str, episode_id: str, config: Path = CONFIG) -> dict:
    design = plan(config)
    runs = [r for r in design["runs"] if r["sequence"] == sequence]
    if not runs:
        raise ValueError("unregistered development sequence")
    if episode_id == "legacy_noise":
        episode = dict(id=episode_id, kind="imu_noise", start_s=60.0,
                       duration_s=20.0, end_s=80.0, severity=0.6, seed=42)
    else:
        raw = config.read_bytes()
        blob = hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest()
        if blob != AUDITED_PLAN_BLOB:
            raise ValueError("diversity plan differs from timing-audited revision")
        matches = [r["episode"] for r in runs if r["episode"]["id"] == episode_id]
        if len(matches) != 1:
            raise ValueError("unregistered episode")
        episode = matches[0]
    condition = (f'{episode["kind"]}_severity_{float(episode["severity"])}'
                 f'_start_{float(episode["start_s"])}_duration_{float(episode["duration_s"])}')
    return {"sequence": sequence, "split": runs[0]["split"], "episode": episode,
            "condition": condition, "plan_sha256": sha(config),
            "timing_audit_run": AUDIT_RUN if episode_id != "legacy_noise" else None,
            "git_revision": os.environ.get("GITHUB_SHA"), "confirmatory": False,
            "training_authorized": False, "test_partition_loaded": False}


def verify(selection: dict, root: Path) -> dict:
    def read(name: str) -> dict:
        return json.loads((root / name).read_text())

    acquisition = read("development_acquisition_receipt.json")
    clean = read("clean_bag_receipt.json")
    degradation = read("degradation_receipt.json")
    rewrite = read("noise_bag_receipt.json")
    episode = dict(selection["episode"])
    episode.pop("id")
    if (acquisition["sequence"] != selection["sequence"]
            or acquisition["split"] != selection["split"]
            or acquisition["checksum_status"] != "predeclared_verified"
            or any(r.get("confirmatory") is not False
                   for r in (acquisition, clean, degradation, rewrite))
            or clean.get("ground_truth_in_bag") is not False
            or clean["source_receipt_sha256"] != sha(root / "development_acquisition_receipt.json")
            or acquisition["conversion_manifest_sha256"] != sha(root / "portable_acquisition_manifest.json")
            or degradation["source_sequence"] != selection["sequence"]
            or degradation["episode"] != episode
            or degradation["origin_ns"] != clean["first_imu_ns"]
            or degradation.get("episode_clock") != "seconds_since_first_imu_sample"
            or degradation.get("predictor_input") is not False
            or degradation.get("timestamps_preserved") is not True
            or degradation["perturbed_samples"] <= 0
            or clean["last_imu_ns"] - clean["first_imu_ns"] < round((episode["end_s"] + 5) * 1e9)
            or rewrite["source_bag_sha256"] != clean["bag_sha256"]
            or rewrite["degraded_imu_sha256"] != degradation["output_imu_sha256"]
            or rewrite["imu_samples"] != clean["imu_samples"]
            or degradation["total_samples"] != clean["imu_samples"]
            or rewrite["changed_messages"] <= 0):
        raise ValueError("invalid or unverified episode provenance")
    names = ("development_acquisition_receipt.json", "portable_acquisition_manifest.json",
             "clean_bag_receipt.json", "degradation_receipt.json", "noise_bag_receipt.json")
    return {**selection, "receipt_sha256": {name: sha(root / name) for name in names},
            "source_checksum_status": acquisition["checksum_status"],
            "receipt_links_verified": True,
            "claim_boundary": "Development receipt consistency only; not confirmatory source identity."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sequence", required=True)
    parser.add_argument("--episode-id", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--receipt-root", type=Path)
    args = parser.parse_args()
    result = resolve(args.sequence, args.episode_id)
    if args.verify:
        if args.receipt_root is None:
            raise ValueError("receipt root required")
        result = verify(result, args.receipt_root)
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    for key in ("kind", "start_s", "duration_s", "severity", "seed"):
        print(f"{key}={result['episode'][key]}")
    print(f"condition={result['condition']}")


if __name__ == "__main__":
    main()
