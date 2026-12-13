"""Independently verify a pinned TUM-VI metadata inventory ZIP; never fetch data."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit
from zipfile import ZipFile

from scripts.inventory_tumvi_sources import EXPECTED, INDEXES, MAX_METADATA_BYTES, permitted

PINNED_ZIP_SHA256 = "9898251a2424ad3cb94369b20bab17a8224d507863dd6c6bc99f5f903ae0b1d2"
PINNED_JSON_SHA256 = "c6c77e86f6d34add7aabe84bce1562d317f824c4a0d431887644313c27225d99"
PINNED_INDEX_SHA256 = "19b61a0b6c0fcb73b5ca72d88c6604e4eb10c8e8d08ba2ea4a46e2b8b1ba0271"


def verify(path: Path, expected_digest: str = PINNED_ZIP_SHA256) -> dict:
    if path.stat().st_size > MAX_METADATA_BYTES:
        raise ValueError("metadata ZIP too large")
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != expected_digest:
        raise ValueError("inventory ZIP digest mismatch")
    with ZipFile(path) as archive:
        if archive.namelist() != ["tumvi_source_inventory.json"]:
            raise ValueError("unexpected ZIP members")
        member = archive.getinfo("tumvi_source_inventory.json")
        if member.file_size > MAX_METADATA_BYTES:
            raise ValueError("inventory JSON too large")
        raw = archive.read(member)
    json_digest = hashlib.sha256(raw).hexdigest()
    data = json.loads(raw)
    if expected_digest == PINNED_ZIP_SHA256 and (
        json_digest != PINNED_JSON_SHA256 or data.get("index_sha256") != PINNED_INDEX_SHA256
    ):
        raise ValueError("pinned JSON or index digest mismatch")
    if (
        data.get("schema_version") != "SHIELD_VIO_TUMVI_SOURCE_INVENTORY_V1"
        or data.get("index_url") not in INDEXES
        or not re.fullmatch(r"[a-f0-9]{64}", data.get("index_sha256", ""))
        or data.get("archive_resolution") != [512, 512]
        or data.get("image_bit_depth") != 16
        or data.get("sequence_count") != len(EXPECTED)
        or data.get("metadata_only") is not True
        or any(data.get(k) is not False for k in (
            "archive_bytes_verified", "split_registry_frozen", "test_partition_loaded", "confirmatory"
        ))
    ):
        raise ValueError("invalid inventory provenance or scope")
    rows = data["sequences"]
    seen = set()
    for row in rows:
        sequence = row["sequence"]
        family = EXPECTED.get(sequence)
        if family is None or sequence in seen or row.get("family") != family:
            raise ValueError("invalid or duplicate sequence")
        seen.add(sequence)
        name = row["archive_name"]
        if not re.fullmatch(r"dataset-" + re.escape(sequence) + r"_512_16\.tar", name):
            raise ValueError("unexpected archive identity for pinned export")
        for field, filename in (("archive_url", name), ("md5_url", name + ".md5")):
            url = row[field]
            if not permitted(url) or urlsplit(url).path.rsplit("/", 1)[-1] != filename:
                raise ValueError("invalid archive or sidecar URL")
        if (
            not re.fullmatch(r"[a-f0-9]{32}", row.get("published_md5", ""))
            or not re.fullmatch(r"[a-f0-9]{64}", row.get("md5_sidecar_sha256", ""))
            or row.get("ground_truth_coverage") != ("full" if family == "room" else "start_and_end")
            or row.get("ground_truth_intervals_verified") is not False
            or row.get("archive_bytes_verified") is not False
            or "split" not in row or row["split"] is not None
        ):
            raise ValueError("invalid row metadata or scope")
    if seen != set(EXPECTED) or len(rows) != len(EXPECTED):
        raise ValueError("incomplete inventory")
    return {
        "schema_version": "SHIELD_VIO_TUMVI_INVENTORY_VERIFICATION_V1",
        "zip_sha256": digest,
        "json_sha256": json_digest,
        "index_sha256": data["index_sha256"],
        "sequence_count": len(rows),
        "family_counts": dict(sorted(Counter(EXPECTED.values()).items())),
        "metadata_integrity_verified": True,
        "archive_bytes_verified": False,
        "ground_truth_intervals_verified": False,
        "split_registry_frozen": False,
        "test_partition_loaded": False,
        "confirmatory": False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--zip", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.write_text(json.dumps(verify(args.zip), indent=2) + "\n")


if __name__ == "__main__":
    main()
