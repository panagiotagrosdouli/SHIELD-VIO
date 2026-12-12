import pytest

from scripts.inventory_tumvi_sources import EXPECTED, INDEXES, inventory, parse_index, parse_md5


def fixture_index():
    return "".join(f'<a href="dataset-{s}_512_16.tar.gz">archive</a>'
                   f'<a href="dataset-{s}_512_16.tar.gz.md5">MD5</a>'
                   for s in EXPECTED).encode()


def test_metadata_inventory_never_downloads_archives_or_assigns_splits():
    calls = []

    def fetch(url):
        calls.append(url)
        if url == INDEXES[0]:
            return fixture_index()
        assert url.endswith(".md5")
        return ("a" * 32 + "  " + url.rsplit("/", 1)[-1].removesuffix(".md5")).encode()

    result = inventory(fetch)
    assert result["sequence_count"] == 28
    assert len(calls) == 29
    assert all(r["split"] is None and not r["archive_bytes_verified"] for r in result["sequences"])
    assert not result["test_partition_loaded"]
    assert sum(r["ground_truth_coverage"] == "full" for r in result["sequences"]) == 6


def test_reject_incomplete_index_or_wrong_checksum_identity():
    with pytest.raises(ValueError, match="expected exactly one archive"):
        parse_index(INDEXES[0], b"<html></html>")
    with pytest.raises(ValueError, match="does not identify"):
        parse_md5(("a" * 32 + "  other.tar.gz").encode(), "expected.tar.gz")


def test_ignore_external_links():
    rows = parse_index(INDEXES[0], fixture_index() +
                       b'<a href="https://example.com/dataset-room1_512_16.tar.gz">foreign</a>')
    assert len(rows) == 28


def test_uncompressed_tar_is_a_supported_archive_extension():
    rows = parse_index(INDEXES[0], fixture_index().replace(b".tar.gz", b".tar"))
    assert len(rows) == 28
    assert all(r["archive_name"].endswith(".tar") for r in rows)
