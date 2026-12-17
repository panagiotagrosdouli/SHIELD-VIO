"""Bounded development-only TUM-VI room1 archive acquisition and metadata audit."""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import tarfile
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, build_opener
from zipfile import ZipFile

import numpy as np
import yaml

from scripts.inventory_tumvi_sources import permitted
from scripts.verify_tumvi_inventory import verify
from shield_vio.evaluation.reference_support import coverage_receipt

SEQUENCE = "room1"
DEVELOPMENT_ROOMS = ("room1", "room2", "room3", "room4")
MAX_BYTES = 8 * 1024**3
MAX_METADATA = 32 * 1024**2
STREAMS = ("cam0", "cam1", "imu0", "mocap0")
NEEDED = {f"{s}/data.csv" for s in STREAMS} | {
    f"{s}/sensor.yaml" for s in STREAMS[:3]
}


def allowed_archive(url, name):
    return permitted(url) and urlsplit(url).path.rsplit("/", 1)[-1] == name


class ArchiveRedirect(HTTPRedirectHandler):
    def __init__(self, name):
        self.name = name

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not allowed_archive(newurl, self.name):
            raise ValueError("unapproved archive redirect")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def select_development_room(inventory_zip, sequence):
    if sequence not in DEVELOPMENT_ROOMS:
        raise ValueError("not a registered development metadata sequence")
    verification = verify(inventory_zip)
    with ZipFile(inventory_zip) as z:
        inventory = json.loads(z.read("tumvi_source_inventory.json"))
    row = next(r for r in inventory["sequences"] if r["sequence"] == sequence)
    return row, verification


def select_room1(inventory_zip):
    return select_development_room(inventory_zip, SEQUENCE)


def fetch_archive(row, dest, *, sequence=SEQUENCE):
    name = row["archive_name"]
    if (sequence not in DEVELOPMENT_ROOMS or row["sequence"] != sequence
            or name != f"dataset-{sequence}_512_16.tar"):
        raise ValueError("only the designated development smoke sequence is allowed")
    if not allowed_archive(row["archive_url"], name):
        raise ValueError("invalid archive URL")
    md5 = hashlib.md5(usedforsecurity=False)
    sha = hashlib.sha256()
    size = 0
    with build_opener(ArchiveRedirect(name)).open(row["archive_url"], timeout=60) as response:
        if not allowed_archive(response.geturl(), name):
            raise ValueError("unexpected archive URL")
        with dest.open("xb") as out:
            while chunk := response.read(1024 * 1024):
                size += len(chunk)
                if size > MAX_BYTES:
                    raise ValueError("archive exceeds bounded download budget")
                md5.update(chunk)
                sha.update(chunk)
                out.write(chunk)
    if md5.hexdigest() != row["published_md5"]:
        raise ValueError("archive MD5 mismatch")
    return {"archive_bytes": size, "archive_md5": md5.hexdigest(),
            "archive_sha256": sha.hexdigest()}


def read_metadata(path, *, external_calibration=False):
    """Read selected regular-file metadata only; never extract the tar archive."""
    result = {}
    prefixes = set()
    with tarfile.open(path, "r:*") as archive:
        for member in archive:
            parts = PurePosixPath(member.name).parts
            if len(parts) < 3 or parts[-3] != "mav0":
                continue
            key = "/".join(parts[-2:])
            if key not in NEEDED:
                continue
            if (not member.isfile() or member.size > MAX_METADATA or key in result
                    or PurePosixPath(member.name).is_absolute() or ".." in parts):
                raise ValueError(f"invalid metadata member: {key}")
            prefixes.add(parts[:-2])
            with archive.extractfile(member) as stream:
                result[key] = stream.read(MAX_METADATA + 1)
    required = {f"{stream}/data.csv" for stream in STREAMS} if external_calibration else NEEDED
    if not required.issubset(result) or len(prefixes) != 1:
        raise ValueError(f"missing or ambiguous mav0 metadata: missing={sorted(required - set(result))}, prefixes={len(prefixes)}")
    return result


def pinned_openvins_calibration(directory):
    """Validate separately sourced OpenVINS calibration; not archive-native metadata."""
    expected = {"kalibr_imucam_chain.yaml": "4c47b0a2184f2d3bc42af0384eae6eedd0fe98fa",
                "kalibr_imu_chain.yaml": "0b9bca85414922d7d299ccaf3089b5193e50c584"}
    parsed, hashes = {}, {}
    for name, blob in expected.items():
        raw = (directory / name).read_bytes()
        if hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest() != blob:
            raise ValueError("pinned OpenVINS calibration blob mismatch")
        hashes[name] = hashlib.sha256(raw).hexdigest()
        parsed.update(yaml.safe_load(raw.decode().split("\n", 1)[1]))
    normalized = {}
    for stream in STREAMS[:3]:
        data = parsed[stream]
        if stream.startswith("cam"):
            if data["resolution"] != [512, 512] or data["distortion_model"] != "equidistant":
                raise ValueError("unexpected calibration variant")
            # OpenVINS T_cam_imu maps IMU to camera; T_BS maps sensor to IMU.
            transform = np.linalg.inv(np.asarray(data["T_cam_imu"], dtype=float))
        else:
            transform = np.asarray(data["T_i_b"], dtype=float)
            if not np.allclose(transform, np.eye(4)):
                raise ValueError("unexpected IMU reference frame")
        normalized[f"{stream}/sensor.yaml"] = yaml.safe_dump({
            "T_BS": {"rows": 4, "cols": 4, "data": transform.ravel().tolist()},
            "sensor_type": "camera" if stream.startswith("cam") else "imu",
            **{k: data[k] for k in ("camera_model", "distortion_model", "resolution") if k in data}
        }).encode()
    return normalized, {"source": "OpenVINS reference configuration, not native archive calibration",
                        "revision": "69488123ed9362dd44b6f28e7f4680abbff1442b",
                        "raw_sha256": hashes, "git_blob_sha1": expected,
                        "photometric_calibration_verified": False}


def timestamp_summary(data):
    reader = csv.reader(io.StringIO(data.decode("utf-8-sig")))
    header = next(reader)
    if not header or "timestamp" not in header[0].lower():
        raise ValueError("expected timestamp column")
    values = np.asarray([int(row[0]) for row in reader if row], dtype=np.int64)
    if len(values) < 2 or np.any(values < 0) or np.any(values[1:] <= values[:-1]):
        raise ValueError("nonmonotonic or insufficient timestamps")
    dt = np.diff(values)
    median = float(np.median(dt))
    gaps = np.flatnonzero(dt > 3 * median)
    return values, {"count": len(values), "first_ns": int(values[0]),
                    "last_ns": int(values[-1]), "median_rate_hz": 1e9 / median,
                    "gaps_over_3x_median": len(gaps), "largest_gap_s": float(dt.max()*1e-9)}


def audit(metadata):
    times, streams = {}, {}
    for stream in STREAMS:
        times[stream], streams[stream] = timestamp_summary(metadata[f"{stream}/data.csv"])
    calibration = {}
    for stream in STREAMS[:3]:
        key = f"{stream}/sensor.yaml"
        data = yaml.safe_load(metadata[key])
        if not isinstance(data, dict):
            raise ValueError("invalid sensor calibration")
        transform = data.get("T_BS")
        if not isinstance(transform, dict) or transform.get("rows") != 4 or transform.get("cols") != 4:
            raise ValueError("missing 4x4 calibration transform")
        matrix = np.asarray(transform["data"], dtype=float).reshape(4, 4)
        rotation = matrix[:3, :3]
        if (not np.isfinite(matrix).all() or not np.allclose(matrix[3], [0, 0, 0, 1])
                or not np.allclose(rotation.T @ rotation, np.eye(3), atol=1e-5)
                or not np.isclose(np.linalg.det(rotation), 1, atol=1e-5)):
            raise ValueError("invalid rigid transform")
        calibration[stream] = {"sha256": hashlib.sha256(metadata[key]).hexdigest(),
                               "sensor_type": data.get("sensor_type"),
                               "camera_model": data.get("camera_model"),
                               "distortion_model": data.get("distortion_model"),
                               "resolution": data.get("resolution")}
    stereo_matches = len(np.intersect1d(times["cam0"], times["cam1"], assume_unique=True))
    gt = times["mocap0"]
    begin = max(int(times[s][0]) for s in STREAMS)
    end = min(int(times[s][-1]) for s in STREAMS)
    if begin >= end:
        raise ValueError("no common sensor/GT timestamp span")
    # Exploratory fixed 25 ms mocap gap limit, approximately three nominal 120 Hz intervals.
    coverage = coverage_receipt(gt, times["cam0"], max_gap_ns=25_000_000,
        horizons_ns=(500_000_000, 1_000_000_000, 2_000_000_000, 3_000_000_000, 5_000_000_000))
    return {"streams": streams, "calibration": calibration,
            "reference_timestamp_support": coverage,
            "exact_stereo_timestamp_matches": stereo_matches,
            "common_timestamp_span_ns": [begin, end],
            "gt_median_gap_ns": float(np.median(np.diff(gt))),
            "metadata_sha256": {k: hashlib.sha256(v).hexdigest() for k, v in metadata.items()}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sequence", choices=DEVELOPMENT_ROOMS, default=SEQUENCE)
    parser.add_argument("--calibration-dir", type=Path)
    parser.add_argument("--inventory", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    sequence = args.sequence
    row, verification = select_development_room(args.inventory, sequence)
    archive = args.output / row["archive_name"]
    try:
        hashes = fetch_archive(row, archive, sequence=sequence)
        report = {"schema_version": ("SHIELD_VIO_TUMVI_ROOM1_ARCHIVE_RECEIPT_V1" if sequence == SEQUENCE
                                   else "SHIELD_VIO_TUMVI_DEVELOPMENT_ARCHIVE_RECEIPT_V1"),
                  "sequence": sequence, "role": ("development_smoke_only" if sequence == SEQUENCE else "development_metadata_only"),
                  "archive": hashes, "inventory": verification,
                  "archive_bytes_verified": True, "metadata_verified": False,
                  "test_partition_loaded": False, "confirmatory": False}
        (args.output / "archive_receipt.json").write_text(json.dumps(report, indent=2) + "\n")
        print(json.dumps(report, indent=2), flush=True)
        selected = read_metadata(archive, external_calibration=args.calibration_dir is not None)
        provenance = {"source": "native archive sensor.yaml"}
        if args.calibration_dir is not None:
            external, provenance = pinned_openvins_calibration(args.calibration_dir)
            present = set(selected) & set(external)
            if present:
                raise ValueError("unexpected mixed native and external calibration")
            selected.update(external)
        metadata = audit(selected)
        metadata["calibration_provenance"] = provenance
        report = {"schema_version": ("SHIELD_VIO_TUMVI_ROOM1_SMOKE_V1" if sequence == SEQUENCE
                                   else "SHIELD_VIO_TUMVI_DEVELOPMENT_SMOKE_V1"),
                  "sequence": sequence, "role": ("development_smoke_only" if sequence == SEQUENCE else "development_metadata_only"),
                  "inventory": verification, "archive": hashes, **metadata,
                  "archive_bytes_verified": True, "metadata_verified": True, "split_registry_frozen": False,
                  "test_partition_loaded": False, "confirmatory": False,
                  "replay_executed": False, "training_authorized": False,
                  "claim_boundary": "Archive and selected metadata only; not image integrity, full GT coverage or estimator accuracy."}
        (args.output / "receipt.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
        print(json.dumps(report, indent=2, allow_nan=False))
    except Exception as exc:
        (args.output / "failure.json").write_text(json.dumps({"error": str(exc), "type": type(exc).__name__,
            "sequence": sequence, "confirmatory": False}, indent=2) + "\n")
        raise
    finally:
        archive.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
