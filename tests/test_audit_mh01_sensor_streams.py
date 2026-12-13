import pytest
from scripts.audit_mh01_sensor_streams import TOPICS, summarize


def fixture(offset=0, altered=False):
    for topic in TOPICS:
        yield topic, 100 + offset, 100, b"changed" if altered else b"first"
        yield topic, 200 + offset, 200, b"second"


def test_distinguish_record_clock_from_sensor_payload():
    a, b = summarize(fixture()), summarize(fixture(offset=12))
    for topic in TOPICS:
        assert a[topic]["headers"] == b[topic]["headers"]
        assert a[topic]["content"] == b[topic]["content"]
        assert a[topic]["records"] != b[topic]["records"]
        assert b[topic]["min_record_minus_header_ns"] == 12


def test_changed_payload_and_missing_topic():
    a, b = summarize(fixture()), summarize(fixture(altered=True))
    assert a[TOPICS[0]]["content"] != b[TOPICS[0]]["content"]
    with pytest.raises(ValueError, match="missing"):
        summarize(r for r in fixture() if r[0] != TOPICS[0])


def test_nonmonotonic_header():
    with pytest.raises(ValueError, match="non-increasing"):
        summarize([*fixture(), (TOPICS[0], 300, 100, b"x")])
