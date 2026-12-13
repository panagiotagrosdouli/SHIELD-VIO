import hashlib
import json
from zipfile import ZipFile

import pytest

from scripts.inventory_tumvi_sources import EXPECTED, INDEXES
from scripts.verify_tumvi_inventory import verify


def fixture():
    rows = []
    for sequence, family in EXPECTED.items():
        name = f"dataset-{sequence}_512_16.tar"
        rows.append({
            "sequence": sequence, "family": family, "archive_name": name,
            "archive_url": INDEXES[0] + name, "md5_url": INDEXES[0] + name + ".md5",
            "published_md5": "a" * 32, "md5_sidecar_sha256": "b" * 64,
            "ground_truth_coverage": "full" if family == "room" else "start_and_end",
            "ground_truth_intervals_verified": False, "archive_bytes_verified": False,
            "split": None,
        })
    return {
        "schema_version": "SHIELD_VIO_TUMVI_SOURCE_INVENTORY_V1",
        "index_url": INDEXES[0], "index_sha256": "c" * 64,
        "archive_resolution": [512, 512], "image_bit_depth": 16,
        "sequence_count": 28, "metadata_only": True, "sequences": rows,
        "archive_bytes_verified": False, "split_registry_frozen": False,
        "test_partition_loaded": False, "confirmatory": False,
    }


def write_zip(tmp_path, data, extra=False):
    path = tmp_path / "inventory.zip"
    with ZipFile(path, "w") as archive:
        archive.writestr("tumvi_source_inventory.json", json.dumps(data))
        if extra:
            archive.writestr("extra", "not allowed")
    return path, hashlib.sha256(path.read_bytes()).hexdigest()


def test_exact_inventory(tmp_path):
    path, digest = write_zip(tmp_path, fixture())
    result = verify(path, digest)
    assert result["sequence_count"] == 28
    assert result["metadata_integrity_verified"]
    assert not result["archive_bytes_verified"]
    assert not result["test_partition_loaded"]


@pytest.mark.parametrize("change", ["duplicate", "missing", "foreign", "split", "md5", "family", "heldout"])
def test_reject_invalid_inventory(tmp_path, change):
    data = fixture()
    row = data["sequences"][0]
    if change == "duplicate":
        data["sequences"][-1] = row
    elif change == "missing":
        data["sequences"].pop()
    elif change == "foreign":
        row["archive_url"] = "https://example.com/" + row["archive_name"]
    elif change == "split":
        row["split"] = "test"
    elif change == "md5":
        row["published_md5"] = "invalid"
    elif change == "family":
        row["family"] = "room" if row["family"] != "room" else "corridor"
    else:
        data["test_partition_loaded"] = True
    path, digest = write_zip(tmp_path, data)
    with pytest.raises(ValueError):
        verify(path, digest)


def test_wrong_digest_and_extra_member(tmp_path):
    path, digest = write_zip(tmp_path, fixture(), extra=True)
    with pytest.raises(ValueError, match="digest mismatch"):
        verify(path, "0" * 64)
    with pytest.raises(ValueError, match="unexpected ZIP members"):
        verify(path, digest)
