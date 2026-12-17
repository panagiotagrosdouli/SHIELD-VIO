"""Evaluate already acquired development rooms with two independent implementations."""
from __future__ import annotations

import argparse
import io
import json
import re
from pathlib import Path
from zipfile import ZipFile

import numpy as np

from scripts.crosscheck_tumvi_room1_pose import checked, pose_diagnostics
from scripts.evaluate_tumvi_room1_openvins import parse_reference, evaluate, prefix_position_diagnostic
from shield_vio.experiments.openvins_adapter import _parse_states

# Immutable observed evidence: source metadata run 50014064261, replay run 50018731468.
ROOMS = {
    "room2": {
        "artifact_id": 17101235152,
        "replay_sha": "f1401349e4a2e1ae15b23c02cd745b02ff0ddb62e25665aba5579591b72a73fa",
        "source_sha": "70343c5bbd9d674d0a2790bf934ee7d9cc08c1dea7cd77747a5557e4c94973f6",
        "reference_sha": "da8e819b98d75398c86cc723f9236b9ae4e621f754f52073e0af78395bc43d5e",
        "states": 2777, "reference_rows": 15477, "camera_pairs": 2882,
    },
    "room3": {
        "artifact_id": 17101026712,
        "replay_sha": "fa3788e4e91432bee2983110bb0627fd167d495a8e64ce3d1c47403408f1738b",
        "source_sha": "66ff297e6600e882277d21e21af5ec9fb33864ec0b759dcc0b629cf551a3c824",
        "reference_sha": "7fe5023521d9adc57dd999c600462328cec54c76f762ee507c85165a509d45de",
        "states": 2738, "reference_rows": 15200, "camera_pairs": 2821,
    },
    "room4": {
        "artifact_id": 17102315847,
        "replay_sha": "8ab69c1f6f35b25c32610a524ae07a81be4cb76087bbdba542b912a63b26186c",
        "source_sha": "2c3633407693988cf24faef5f874cba08bbc3c2d2ec1168c86b6da55ae9f2e68",
        "reference_sha": "073a3e957efa8ff638ea41402cac9654b40897631d566a3ffee090208597db2a",
        "states": 2137, "reference_rows": 13075, "camera_pairs": 2228,
    },
}


def registered_room(sequence):
    if sequence not in ROOMS:
        raise ValueError("unregistered archived development replay")
    record = ROOMS[sequence]
    for key in ("replay_sha", "source_sha", "reference_sha"):
        if re.fullmatch(r"[a-f0-9]{64}", record[key]) is None:
            raise ValueError("invalid pinned hash")
    return record


def check_agreement(primary, prefix, independent):
    comparisons = [(primary["associated_rows"],independent["global_position_m"]["count"]),
                   (prefix["fit_rows"],independent["prefix_fit_count"]),
                   (prefix["suffix_supported_rows"],independent["suffix_position_m"]["count"])]
    if any(a != b for a,b in comparisons):
        raise ValueError("support counts disagree")
    for a,b in [(primary["ate_rmse_m"], independent["global_position_m"]["rmse"]),
                (prefix["suffix_position_rmse_m"], independent["suffix_position_m"]["rmse"])]:
        if not np.isclose(a,b,rtol=0,atol=1e-8):
            raise ValueError("independent RMSE crosscheck failed")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sequence", choices=tuple(ROOMS), required=True)
    for name in ("replay", "reference", "output"):
        parser.add_argument("--"+name,type=Path,required=True)
    args = parser.parse_args()
    pin = registered_room(args.sequence)
    checked(args.replay,pin["replay_sha"])
    raw = checked(args.reference,pin["reference_sha"])
    rt,rp = parse_reference(raw)
    if len(rt)!=pin["reference_rows"]:
        raise ValueError("reference row count mismatch")
    # parse_reference has already validated exact CSV schema and all quaternion norms.
    rq = np.loadtxt(io.BytesIO(raw),delimiter=",",comments="#",usecols=(5,6,7,4))
    args.output.mkdir(parents=True,exist_ok=False)
    with ZipFile(args.replay) as archive:
        receipt = json.loads(archive.read("bag_receipt.json"))
        replay = json.loads(archive.read("replay_receipt.json"))
        if (receipt["sequence"]!=args.sequence or replay["sequence"]!=args.sequence
            or receipt["source"]["archive_sha256"]!=pin["source_sha"]
            or receipt["camera_pairs"]!=pin["camera_pairs"]
            or receipt["ground_truth_in_bag"] is not False
            or replay["state_rows"]!=pin["states"]
            or replay["test_partition_loaded"] is not False):
            raise ValueError("unexpected archived replay provenance")
        for name in ("state_estimate.txt","state_deviation.txt"):
            (args.output/name).write_bytes(archive.read("raw/"+name))
    states = _parse_states(args.output/"state_estimate.txt",args.output/"state_deviation.txt")
    if len(states)!=pin["states"]:
        raise ValueError("state count mismatch")
    t = np.asarray([round(s.timestamp_imu_s*1e9) for s in states],dtype=np.int64)
    ep = np.array([s.position for s in states])
    eq = np.array([s.orientation_wxyz[[1,2,3,0]] for s in states])
    primary = evaluate(t,ep,rt,rp)
    prefix = prefix_position_diagnostic(t,ep,rt,rp)
    independent = pose_diagnostics(t,ep,eq,rt,rp,rq)
    check_agreement(primary,prefix,independent)
    result = {"sequence":args.sequence,"provenance":pin,"retrospective":primary,
              "fixed_prefix":prefix,"independent_pose":independent,
              "independent_position_crosscheck_passed":True,
              "confirmatory":False,"training_authorized":False,"test_partition_loaded":False,
              "failure_labels_generated":False}
    (args.output/"pose_evaluation.json").write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    print(json.dumps(result,indent=2,allow_nan=False))


if __name__=="__main__":
    main()
