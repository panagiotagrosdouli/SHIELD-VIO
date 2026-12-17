import pytest
from scripts.build_tumvi_room1_ros1 import SOURCE_HASHES, require_source_hash


def test_exact_reviewed_development_sources_only():
    assert set(SOURCE_HASHES) == {"room1", "room2", "room3", "room4"}
    assert len(set(SOURCE_HASHES.values())) == 4
    for sequence, digest in SOURCE_HASHES.items():
        require_source_hash(sequence, digest)
    with pytest.raises(ValueError):
        require_source_hash("room5", SOURCE_HASHES["room1"])
    with pytest.raises(ValueError):
        require_source_hash("room2", SOURCE_HASHES["room3"])
