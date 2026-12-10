"""Assemble the explicitly identified development recovery, without modifying inputs."""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from pathlib import Path

SEQUENCES = ("MH_02_easy", "V1_01_easy", "MH_03_medium", "V2_01_easy", "V2_02_medium")
RECOVERED = "V1_02_medium"
CAM1 = "103bbbf304d36e651249e21aad0ab9ec13fb0ea5fc3c3259f65dbdc9f112ce28"
SUBSET = "cbf0235c70d4d81bc145a1bf76db8c70c863f9166d64a484319ab85de9cad346"
PAIRING = {"policy": "registered_v102_single_terminal_cam1_omission",
           "omitted_cam0_ns": [], "omitted_cam1_ns": [1403715609412143104]}


def assemble(original: Path, recovered: Path, output: Path) -> dict:
    receipt_path = recovered / "development_acquisition_receipt.json"
    acquisition = json.loads(receipt_path.read_text())
    bag = json.loads((recovered / "clean_bag_receipt.json").read_text())
    if (acquisition.get("sequence") != RECOVERED or acquisition.get("split") != "calibration"
            or acquisition.get("confirmatory") is not False
            or acquisition.get("source", {}).get("subset_sha256") != SUBSET
            or acquisition.get("conversion_summary", {}).get("cam1_subset_sha256") != CAM1
            or bag.get("source_receipt_sha256") != hashlib.sha256(receipt_path.read_bytes()).hexdigest()
            or bag.get("camera_pairs") != 1710 or bag.get("stereo_pairing") != PAIRING):
        raise ValueError("recovery receipt, source identity or stereo pairing mismatch")
    sources = {s: original / f"openvins-stereo-{s}" for s in SEQUENCES}
    sources[RECOVERED] = recovered
    for sequence, base in sources.items():
        for condition in ("clean", "noise"):
            path = base / condition / "canonical_v3" / "manifest.json"
            if json.loads(path.read_text()).get("sequence") != sequence:
                raise ValueError("unexpected canonical sequence identity")
    output.mkdir(parents=True, exist_ok=False)
    for sequence, base in sources.items():
        shutil.copytree(base, output / f"openvins-stereo-{sequence}")
    return {"original_run_id": 48503753343, "recovery_run_id": 48508011321,
            "source_by_sequence": {s: 48508011321 if s == RECOVERED else 48503753343 for s in sources},
            "recovered_cam1_subset_sha256": CAM1, "stereo_pairing": PAIRING,
            "original_failed_artifact_replaced_only_in_derived_corpus": True,
            "confirmatory": False, "training_authorized": False, "test_partition_loaded": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("original", "recovered", "output", "receipt"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    report = assemble(args.original, args.recovered, args.output)
    args.receipt.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
