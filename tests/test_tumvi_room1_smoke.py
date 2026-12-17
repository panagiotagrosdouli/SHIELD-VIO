import io
import tarfile

import pytest

from scripts.audit_tumvi_room1 import NEEDED, allowed_archive, read_metadata, timestamp_summary


def test_timestamp_summary_and_reject_duplicate():
    _, result = timestamp_summary(b"#timestamp [ns],x\n100,0\n200,1\n300,2\n")
    assert result["count"] == 3
    assert result["gaps_over_3x_median"] == 0
    with pytest.raises(ValueError):
        timestamp_summary(b"#timestamp [ns]\n100\n100\n")


def test_only_exact_archive_url():
    base = "https://cdn2.vision.in.tum.de/tumvi/exported/euroc/512_16/"
    name = "dataset-room1_512_16.tar"
    assert allowed_archive(base + name, name)
    assert not allowed_archive(base + "dataset-room2_512_16.tar", name)
    assert not allowed_archive("https://example.com/" + name, name)


def test_select_metadata_without_extracting(tmp_path):
    path = tmp_path / "example.tar"
    with tarfile.open(path, "w") as archive:
        for key in NEEDED:
            entry = tarfile.TarInfo("dataset/mav0/" + key)
            entry.size = 3
            archive.addfile(entry, io.BytesIO(b"abc"))
    assert set(read_metadata(path)) == NEEDED
    assert list(tmp_path.iterdir()) == [path]

def test_tumvi_mocap_not_euroc_groundtruth(tmp_path):
    assert "mocap0/data.csv" in NEEDED
    assert "state_groundtruth_estimate0/data.csv" not in NEEDED
    path = tmp_path / "wrong_layout.tar"
    with tarfile.open(path, "w") as archive:
        for key in NEEDED:
            if key == "mocap0/data.csv":
                key = "state_groundtruth_estimate0/data.csv"
            entry = tarfile.TarInfo("dataset/mav0/" + key)
            entry.size = 3
            archive.addfile(entry, io.BytesIO(b"abc"))
    with pytest.raises(ValueError, match="mocap0/data.csv"):
        read_metadata(path)
