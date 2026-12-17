import pytest
from scripts.audit_uzh_fpv_development_source import acquire, summarize, URL, SEQUENCE


def test_reject_other_flight_or_url_before_io(tmp_path):
    with pytest.raises(ValueError, match="unregistered"):
        acquire("outdoor_forward_1", URL, tmp_path / "source")
    with pytest.raises(ValueError, match="unregistered"):
        acquire(SEQUENCE, "https://example.com/data.bag", tmp_path / "source")
    assert not list(tmp_path.iterdir())


def test_timestamp_summary():
    assert summarize([100, 200, 300])["count"] == 3
    with pytest.raises(ValueError):
        summarize([100, 100, 200])
