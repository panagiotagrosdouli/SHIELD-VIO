"""Acquire and verify the missing MH_01_easy training source without fitting or replay."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import yaml

from scripts.acquire_euroc_development import _download, _file_sha256, _openvins_inputs
from scripts.build_euroc_stereo_ros1_bag import build_bag
from scripts.convert_euroc_rosbag import convert_rosbag
from shield_vio.datasets.splits import load_paper_split

SEQUENCE = "MH_01_easy"
SMOKE = Path("configs/paper/openvins_euroc_smoke_v1.yaml")
SPLITS = Path("configs/paper/public_dataset_splits.yaml")
SOURCE_REGISTRY = Path("configs/paper/euroc_development_sources.yaml")
PINNED_SHA = "57f440ccd68ec8dc8f9461269f5909656b86198bac3adfd677b1fcc7a1428fa9"
PINNED_URL = (
    "https://huggingface.co/datasets/kavehsgh/EuRoC_MAV_Dataset_Machine_Hall_Easy_01/"
    "resolve/main/MH_01_easy.bag?download=true"
)
PINNED_REVISION = "69488123ed9362dd44b6f28e7f4680abbff1442b"


def source_plan(smoke=SMOKE, splits=SPLITS, registry=SOURCE_REGISTRY):
    config = yaml.safe_load(smoke.read_text())
    source = config["source"]
    if (
        config.get("sequence") != SEQUENCE or config.get("split") != "train"
        or source.get("kind") != "checksum_verified_ros1_bag_mirror"
        or source.get("sha256") != PINNED_SHA or source.get("url") != PINNED_URL
        or config.get("openvins_revision") != PINNED_REVISION
    ):
        raise ValueError("unexpected MH_01_easy source provenance")
    split = load_paper_split(splits)
    split.assert_run_membership("euroc", SEQUENCE, "train")
    entries = yaml.safe_load(registry.read_text())["sequences"]
    if SEQUENCE in entries:
        raise ValueError("source already in stereo registry; review extension protocol")
    return {"sequence": SEQUENCE, "split": "train", "source_url": PINNED_URL,
            "source_sha256": PINNED_SHA, "openvins_revision": PINNED_REVISION,
            "confirmatory": False, "training_authorized": False, "test_partition_loaded": False}


def acquire(work: Path, output: Path):
    plan = source_plan()
    if output.exists() and any(output.iterdir()):
        raise FileExistsError("refusing to overwrite preflight output")
    output.mkdir(parents=True, exist_ok=True)
    work.mkdir(parents=True, exist_ok=True)
    bag = work / "MH_01_easy.bag"
    if not bag.is_file():
        _download(PINNED_URL, bag)
    if _file_sha256(bag) != PINNED_SHA:
        raise ValueError("MH_01_easy source checksum mismatch")
    gt, imucam, imu = _openvins_inputs(
        work, revision=PINNED_REVISION, ground_truth_file=SEQUENCE + ".txt",
    )
    source = work / "asl"
    if source.exists() and any(source.iterdir()):
        raise FileExistsError("refusing to overwrite ASL conversion")
    convert_rosbag(
        bag, source, sequence=SEQUENCE, expected_bag_sha256=PINNED_SHA,
        source_url=PINNED_URL, openvins_ground_truth=gt,
        openvins_imucam_calibration=imucam, openvins_imu_calibration=imu,
        openvins_revision=PINNED_REVISION,
        evidence_scope="PUBLIC_DATASET_DEVELOPMENT_ACQUISITION",
    )
    manifest = source / "portable_acquisition_manifest.json"
    receipt = {**plan, "checksum_status": "predeclared_verified",
               "conversion_manifest_sha256": _file_sha256(manifest),
               "openvins_inputs_sha256": {p.name: _file_sha256(p) for p in (gt, imucam, imu)}}
    (source / "development_acquisition_receipt.json").write_text(json.dumps(receipt, indent=2) + "\n")
    clean = build_bag(source, work / "clean.bag")
    if clean["ground_truth_in_bag"] is not False:
        raise ValueError("ground truth must not be in replay bag")
    result = {**receipt, "sensor_only_bag": clean, "source_preflight_pass": True,
              "replay_executed": False, "timing_audited": False, "corpus_extended": False}
    (output / "mh01_stereo_source_preflight.json").write_text(json.dumps(result, indent=2) + "\n")
    (output / manifest.name).write_bytes(manifest.read_bytes())
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(acquire(args.work_dir, args.output), indent=2))


if __name__ == "__main__":
    main()
