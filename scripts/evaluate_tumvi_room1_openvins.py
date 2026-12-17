"""Retrospective position-only evaluation of the verified room1 OpenVINS replay."""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import re
from pathlib import Path
from zipfile import ZipFile

import numpy as np

from shield_vio.evaluation.reference_support import continuous_reference_support
from shield_vio.evaluation.trajectory_metrics import align_positions_se3
from shield_vio.experiments.openvins_adapter import _parse_states

REPLAY_SHA = "56b8540703649ed73cbf7d0f7efaedca5e79d7dab93e2f811fbbb4b8a9cdd977"
REFERENCE_SHA = "24c577e2dcddcd54a4b5d9d988277d00b3b1b64785033bce93775da75eb95fa5"
SOURCE_SHA = "20354392eab5cc82c9770ed29cf0130c5acce0db54a257571499008fb34c398f"
HEADER = ("#timestamp [ns]", "p_RS_R_x [m]", "p_RS_R_y [m]", "p_RS_R_z [m]",
          "q_RS_w []", "q_RS_x []", "q_RS_y []", "q_RS_z []")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def validate_sha256_pins():
    for value in (REPLAY_SHA, REFERENCE_SHA, SOURCE_SHA):
        if re.fullmatch(r"[0-9a-f]{64}", value) is None:
            raise ValueError("invalid pinned SHA-256 literal")


def parse_reference(raw):
    reader = csv.reader(io.StringIO(raw.decode("utf-8-sig")))
    if tuple(x.strip() for x in next(reader)) != HEADER:
        raise ValueError("unexpected calibrated mocap CSV schema")
    stamps, poses = [], []
    for row in reader:
        if len(row) != 8:
            raise ValueError("unexpected mocap row width")
        stamps.append(int(row[0]))
        poses.append([float(x) for x in row[1:]])
    t = np.asarray(stamps, dtype=np.int64)
    p = np.asarray(poses, dtype=float)
    if len(t) < 3 or np.any(t < 0) or np.any(np.diff(t) <= 0):
        raise ValueError("invalid reference timestamps")
    if not np.isfinite(p).all() or np.any(np.abs(np.linalg.norm(p[:, 3:], axis=1)-1) > 1e-3):
        raise ValueError("invalid reference position or quaternion")
    return t, p[:, :3]


def associate(reference_ns, reference_xyz, query_ns, *, max_gap_ns=25_000_000):
    segments, _, _ = continuous_reference_support(reference_ns, query_ns, max_gap_ns=max_gap_ns)
    q = np.asarray(query_ns, dtype=np.int64)
    t = np.asarray(reference_ns, dtype=np.int64)
    p = np.asarray(reference_xyz, dtype=float)
    if p.shape != (len(t), 3) or not np.isfinite(p).all():
        raise ValueError("invalid reference position matrix")
    result = np.full((len(q), 3), np.nan)
    for i in np.flatnonzero(segments >= 0):
        j = int(np.searchsorted(t, q[i]))
        if j < len(t) and t[j] == q[i]:
            result[i] = p[j]
        else:
            if j == 0 or j == len(t) or t[j]-t[j-1] > max_gap_ns:
                raise ValueError("reference support invariant violated")
            weight = float(q[i]-t[j-1])/float(t[j]-t[j-1])
            result[i] = p[j-1] + weight*(p[j]-p[j-1])
    return result, segments


def evaluate(t, estimated, reference_t, reference_p):
    t = np.asarray(t, dtype=np.int64)
    estimated = np.asarray(estimated, dtype=float)
    if estimated.shape != (len(t),3) or not np.isfinite(estimated).all():
        raise ValueError("invalid estimated positions")
    target, ids = associate(reference_t, reference_p, t)
    valid = ids >= 0
    if valid.sum() < 3 or np.linalg.matrix_rank(estimated[valid]-estimated[valid].mean(axis=0)) < 2:
        raise ValueError("insufficient noncollinear supported estimates")
    aligned, rotation, translation = align_positions_se3(estimated[valid], target[valid])
    errors = np.linalg.norm(aligned-target[valid], axis=1)
    return {"state_rows": len(t), "associated_rows": int(valid.sum()),
            "unsupported_rows": int((~valid).sum()), "associated_fraction": float(valid.mean()),
            "ate_rmse_m": float(np.sqrt(np.mean(errors**2))),
            "ate_median_m": float(np.median(errors)), "ate_max_m": float(np.max(errors)),
            "alignment": "global_SE3_no_scale_retrospective", "reference_gap_limit_ns": 25_000_000,
            "reference_clock": "imu", "alignment_rotation": rotation.tolist(),
            "alignment_translation": translation.tolist(), "confirmatory": False,
            "failure_labels_generated": False, "training_authorized": False,
            "test_partition_loaded": False}


def prefix_position_diagnostic(t, estimated, reference_t, reference_p, *, prefix_ns=15_000_000_000):
    """Fixed-prefix alignment diagnostic; never fit to the scored suffix."""
    t = np.asarray(t, dtype=np.int64)
    estimated = np.asarray(estimated, dtype=float)
    if estimated.shape != (len(t), 3) or not np.isfinite(estimated).all():
        raise ValueError("invalid estimated positions")
    if not isinstance(prefix_ns, int) or prefix_ns <= 0 or t[-1]-t[0] <= prefix_ns:
        raise ValueError("insufficient duration after fixed alignment prefix")
    target, ids = associate(reference_t, reference_p, t)
    # An interpolation at the cutoff must not use a reference sample after it.
    cutoff = int(t[0]) + prefix_ns
    right = np.searchsorted(reference_t, t, side="left")
    right = np.minimum(right, len(reference_t)-1)
    fit = (ids >= 0) & (t <= cutoff) & (np.asarray(reference_t)[right] <= cutoff)
    for p in (estimated[fit], target[fit]):
        if len(p) < 3 or np.linalg.matrix_rank(p-p.mean(axis=0)) < 2:
            raise ValueError("fixed alignment prefix is geometrically degenerate")
    _, rotation, translation = align_positions_se3(estimated[fit], target[fit])
    valid = (t > cutoff) & (ids >= 0)
    if not np.any(valid):
        raise ValueError("no supported post-prefix positions")
    errors = np.linalg.norm(estimated[valid] @ rotation.T + translation-target[valid], axis=1)
    return {"prefix_ns": prefix_ns, "alignment_cutoff_ns": cutoff, "fit_rows": int(fit.sum()),
            "suffix_state_rows": int((t > cutoff).sum()), "suffix_supported_rows": int(valid.sum()),
            "suffix_unsupported_rows": int(((t > cutoff) & (ids < 0)).sum()),
            "suffix_position_rmse_m": float(np.sqrt(np.mean(errors**2))),
            "suffix_position_median_m": float(np.median(errors)),
            "suffix_position_max_m": float(np.max(errors)),
            "suffix_samples_over_1m": int((errors > 1.).sum()),
            "alignment_rotation": rotation.tolist(), "alignment_translation": translation.tolist(),
            "alignment": "fixed_15s_prefix_SE3_no_scale" if prefix_ns == 15_000_000_000 else "fixed_prefix_SE3_no_scale",
            "evaluation_only": True, "failure_labels_generated": False,
            "note": "Position samples over threshold are not persistent events or composite failure labels."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--replay", type=Path, required=True)
    parser.add_argument("--reference", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    validate_sha256_pins()
    args.output.mkdir(parents=True, exist_ok=False)
    if digest(args.replay.read_bytes()) != REPLAY_SHA:
        raise ValueError("unexpected replay artifact SHA")
    raw = args.reference.read_bytes()
    if digest(raw) != REFERENCE_SHA:
        raise ValueError("pinned upstream reference differs from verified native room1 CSV")
    ref_t, ref_p = parse_reference(raw)
    if len(ref_t) != 16541:
        raise ValueError("unexpected reference row count")
    with ZipFile(args.replay) as archive:
        receipt = json.loads(archive.read("bag_receipt.json"))
        if receipt["sequence"] != "room1" or receipt["source"]["archive_sha256"] != SOURCE_SHA or receipt["ground_truth_in_bag"] is not False:
            raise ValueError("unexpected replay provenance")
        for name in ("state_estimate.txt", "state_deviation.txt"):
            (args.output/name).write_bytes(archive.read("raw/"+name))
    states = _parse_states(args.output/"state_estimate.txt", args.output/"state_deviation.txt")
    if len(states) != 2688:
        raise ValueError("unexpected archived state count")
    t = np.asarray([round(s.timestamp_imu_s*1e9) for s in states], dtype=np.int64)
    result = evaluate(t, [s.position for s in states], ref_t, ref_p)
    try:
        result["prefix_position_diagnostic"] = prefix_position_diagnostic(t, [s.position for s in states], ref_t, ref_p)
    except ValueError as exc:
        result["prefix_position_diagnostic"] = {"status": "not_observable", "reason": str(exc)}
    result.update(sequence="room1", replay_sha256=REPLAY_SHA, reference_sha256=REFERENCE_SHA,
                  reference_rows=len(ref_t), reference_frame="calibrated IMU body position in mocap world",
                  claim_boundary="Retrospective ATE, not causal error or failure labels.")
    (args.output/"position_evaluation.json").write_text(json.dumps(result, indent=2, allow_nan=False)+"\n")
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
