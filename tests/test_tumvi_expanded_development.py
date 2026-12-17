import pytest

from scripts.audit_tumvi_room1 import DEVELOPMENT_ROOMS, fetch_archive, select_development_room


def test_only_four_prospective_development_rooms():
    assert DEVELOPMENT_ROOMS == ("room1", "room2", "room3", "room4")


@pytest.mark.parametrize("sequence", ["room5", "room6", "slides1", "outdoors1", "unknown"])
def test_heldout_and_unknown_rejected_before_io(tmp_path, sequence):
    with pytest.raises(ValueError, match="registered development"):
        select_development_room(tmp_path / "does-not-exist.zip", sequence)
    with pytest.raises(ValueError, match="designated development"):
        fetch_archive({"sequence": sequence, "archive_name": f"dataset-{sequence}_512_16.tar"},
                      tmp_path / "never-created", sequence=sequence)


def test_wrong_sequence_archive_rejected_before_network(tmp_path):
    with pytest.raises(ValueError, match="designated development"):
        fetch_archive({"sequence": "room3", "archive_name": "dataset-room2_512_16.tar"},
                      tmp_path / "never-created", sequence="room3")
