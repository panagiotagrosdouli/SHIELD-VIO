"""Bind native telemetry to exact archived degraded-state exports."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile

from scripts.audit_tumvi_gyro_pose_criteria import PINS, validate_receipt
from scripts.audit_openvins_telemetry import audit, sha
from scripts.build_openvins_telemetry_sidecar import build

# Same source sensor data and field-level perturbation must be reproduced.
# ROS bag container hashes can depend on serialization metadata, so compare
# the timestamp/payload digests rather than demand identical bag containers.
FAULT_KEYS=("sequence","condition","start_ns","end_ns_exclusive","gyro_z_step_rad_s",
            "changed_imu_samples","message_counts","input_imu_sha256","output_imu_sha256",
            "camera_payloads_unchanged","accelerometer_unchanged","timestamps_unchanged",
            "outside_episode_imu_unchanged","output_readback_verified","ground_truth_in_bag",
            "predictor_input","confirmatory","training_authorized","test_partition_loaded")


def validate_delivery(archived, current):
    if any(current[k]!=archived[k] for k in FAULT_KEYS):
        raise ValueError("degraded payload identity mismatch")
    if current["maximum_delta_error_rad_s"]>1e-12:
        raise ValueError("gyro delta verification failed")


def prepare(archive, receipts, root, condition):
    expected=PINS[condition][0]
    if sha(archive)!=expected:
        raise ValueError("archived replay hash mismatch")
    bag=json.loads((receipts/"bag_receipt.json").read_text())
    fault=json.loads((receipts/"fault_receipt.json").read_text())
    with ZipFile(archive) as z:
        oldbag,replay,oldfault=(json.loads(z.read(n+"_receipt.json")) for n in ("bag","replay","fault"))
        validate_receipt(oldbag,replay,oldfault,condition)
        validate_receipt(bag,replay,fault,condition)
        validate_delivery(oldfault,fault)
        if (bag["camera_pixel_sha256"]!=oldbag["camera_pixel_sha256"]
            or bag["source"]["archive_sha256"]!=oldbag["source"]["archive_sha256"]):
            raise ValueError("camera or source identity mismatch")
        raw=root/"baseline/clean/raw"
        raw.mkdir(parents=True,exist_ok=False)
        for n in ("state_estimate.txt","state_deviation.txt"):
            (raw/n).write_bytes(z.read("raw/"+n))
    result={"sequence":"room1","condition":condition,"archived_zip_sha256":expected,
            "fault_receipt_sha256":sha(receipts/"fault_receipt.json"),
            "bag_receipt_sha256":sha(receipts/"bag_receipt.json"),
            "baseline_hashes":{n:sha(raw/n) for n in ("state_estimate.txt","state_deviation.txt")},
            "training_authorized":False,"test_partition_loaded":False}
    (root/"condition_identity.json").write_text(json.dumps(result,indent=2)+"\n")
    return result


def finalize(archive,receipts,root,condition):
    identity=json.loads((root/"condition_identity.json").read_text())
    if (identity["sequence"]!="room1" or identity["condition"]!=condition
        or identity["archived_zip_sha256"]!=PINS[condition][0]
        or sha(archive)!=identity["archived_zip_sha256"]
        or sha(receipts/"fault_receipt.json")!=identity["fault_receipt_sha256"]
        or sha(receipts/"bag_receipt.json")!=identity["bag_receipt_sha256"]):
        raise ValueError("condition binding mismatch")
    for n,d in identity["baseline_hashes"].items():
        if sha(root/"baseline/clean/raw"/n)!=d:
            raise ValueError("baseline changed")
    # 'clean/raw' is a legacy directory name, NOT a condition designation.
    # Condition identity remains separately bound to the sidecar.
    audit(root,root/"audit",allow_partial_camera=True,sequence="room1",split="development_smoke_only")
    build(root,root/"sidecar",sequence="room1",split="development_smoke_only")
    identity.update({"audit_sha256":sha(root/"audit/telemetry_audit.json"),
                     "sidecar_manifest_sha256":sha(root/"sidecar/sidecar_manifest.json"),
                     "sidecar_csv_sha256":sha(root/"sidecar/openvins_telemetry_features.csv"),
                     "exact_archived_state_match":True,"event_clock_only":True,
                     "claim_boundary":"Degraded development sidecar, no labels, predictor training or wall-clock guarantee."})
    (root/"condition_identity.json").write_text(json.dumps(identity,indent=2)+"\n")
    print(json.dumps(identity,indent=2))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage",choices=("prepare","finalize"))
    p.add_argument("--condition",choices=tuple(PINS),required=True)
    for n in ("archive","receipts","root"):
        p.add_argument("--"+n,type=Path,required=True)
    a=p.parse_args()
    (prepare if a.stage=="prepare" else finalize)(a.archive,a.receipts,a.root,a.condition)
