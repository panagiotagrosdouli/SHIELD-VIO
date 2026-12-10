from __future__ import annotations

import zipfile
from pathlib import Path

import yaml

from scripts.acquire_euroc_development import (
    _extract_source,
    _files_sha256,
    _member_relative_to_sequence,
    _reader_path,
)
from scripts.convert_euroc_rosbag import _sha256, _source_bytes
from shield_vio.datasets.splits import load_paper_split


def test_ros2_archive_detection_and_tree_hash_are_deterministic(tmp_path: Path) -> None:
    archive = tmp_path / "source.zip"
    with zipfile.ZipFile(archive, "w") as handle:
        handle.writestr("bag/metadata.yaml", "rosbag2_bagfile_information: {}\n")
        handle.writestr("bag/data_0.db3", b"fixture sqlite bytes")

    first = tmp_path / "first"
    second = tmp_path / "second"
    _extract_source(archive, first)
    _extract_source(archive, second)

    first_reader = _reader_path(first)
    second_reader = _reader_path(second)
    assert first_reader.name == "bag"
    assert second_reader.name == "bag"
    assert _sha256(first_reader) == _sha256(second_reader)
    assert _source_bytes(first_reader) == _source_bytes(second_reader)
    assert len(_sha256(first_reader)) == 64


def test_development_source_registry_contains_no_test_sequences() -> None:
    root = Path(__file__).parents[1]
    registry = yaml.safe_load(
        (root / "configs/paper/euroc_development_sources.yaml").read_text(
            encoding="utf-8"
        )
    )
    split = load_paper_split(root / "configs/paper/public_dataset_splits.yaml")
    test_sequences = {
        identity.sequence for identity in split.partition("test")
    } | {
        identity.sequence for identity in split.partition("shifted_test")
    }

    entries = registry["sequences"]
    assert entries
    assert not (set(entries) & test_sequences)
    for sequence, entry in entries.items():
        assert entry["split"] in {"train", "calibration", "validation"}
        split.assert_run_membership("euroc", sequence, entry["split"])
        assert entry["source_kind"] == "openvins_google_drive_rosbag2"
        assert entry["google_drive_file_id"]
        assert entry["fallback"]["source_kind"] == "huggingface_aggregate_zip_range"
        assert entry["fallback"]["url"].startswith("https://huggingface.co/")


def test_archive_extraction_rejects_path_traversal(tmp_path: Path) -> None:
    archive = tmp_path / "bad.zip"
    with zipfile.ZipFile(archive, "w") as handle:
        handle.writestr("../escape.txt", "bad")

    try:
        _extract_source(archive, tmp_path / "output")
    except ValueError as exc:
        assert "escapes destination" in str(exc)
    else:
        raise AssertionError("unsafe archive path was not rejected")


def test_sequence_member_matching_is_root_prefix_independent() -> None:
    assert (
        _member_relative_to_sequence(
            "machine_hall/MH_02_easy/mav0/cam0/data/123.png",
            "MH_02_easy",
        )
        == "mav0/cam0/data/123.png"
    )
    assert (
        _member_relative_to_sequence(
            "MH_02_easy/mav0/imu0/data.csv",
            "MH_02_easy",
        )
        == "mav0/imu0/data.csv"
    )
    assert (
        _member_relative_to_sequence(
            "machine_hall/MH_03_medium/mav0/imu0/data.csv",
            "MH_02_easy",
        )
        is None
    )
    assert (
        _member_relative_to_sequence(
            "mav0/cam0/data.csv",
            "MH_02_easy",
        )
        == "mav0/cam0/data.csv"
    )


def test_subset_hash_normalizes_path_representations(tmp_path: Path) -> None:
    root = tmp_path / "subset"
    child = root / "mav0/imu0/data.csv"
    child.parent.mkdir(parents=True)
    child.write_text("fixture\\n", encoding="utf-8")

    absolute_digest = _files_sha256(root.resolve(), [child.resolve()])
    mixed_digest = _files_sha256(root, [child.resolve()])
    assert mixed_digest == absolute_digest
    assert len(mixed_digest) == 64


def test_partition_stereo_subset_handles_relative_root_and_absolute_members(
    tmp_path: Path, monkeypatch
) -> None:
    from scripts.acquire_euroc_development import _partition_camera_subset

    monkeypatch.chdir(tmp_path)
    root = Path("data/euroc/MH_02_easy")
    members = [root / name for name in (
        "mav0/cam0/data.csv", "mav0/imu0/data.csv", "mav0/cam1/data.csv",
    )]
    for path in members:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(str(path), encoding="utf-8")
    absolute = [path.resolve() for path in members]
    left, right = _partition_camera_subset(root, absolute)
    assert left == absolute[:2]
    assert right == absolute[2:]
    assert _files_sha256(root, left) == _files_sha256(root, members[:2])
    assert _partition_camera_subset(root, absolute[:2]) == (absolute[:2], [])


def test_registered_stereo_fallback_hashes_are_present() -> None:
    root = Path(__file__).parents[1]
    registry = yaml.safe_load(
        (root / "configs/paper/euroc_development_sources.yaml").read_text()
    )
    for entry in registry["sequences"].values():
        digest = entry["fallback"]["expected_cam1_subset_sha256"]
        assert len(digest) == 64
        assert all(ch in "0123456789abcdef" for ch in digest)


def test_cam1_checksum_verification_is_separate_and_fails_closed() -> None:
    import pytest

    from scripts.acquire_euroc_development import _cam1_checksum_status

    digest = "a" * 64
    assert _cam1_checksum_status(digest, digest, stereo=True) == "predeclared_verified"
    assert _cam1_checksum_status(digest, None, stereo=True) == "observed_unfrozen"
    assert _cam1_checksum_status(None, digest, stereo=False) is None
    with pytest.raises(ValueError, match="cam1 subset checksum mismatch"):
        _cam1_checksum_status("b" * 64, digest, stereo=True)
    with pytest.raises(ValueError, match="missing cam1"):
        _cam1_checksum_status(None, digest, stereo=True)
