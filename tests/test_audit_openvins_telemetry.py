import pytest

from scripts.audit_openvins_telemetry import parse, timestamp_ns


def rows():
    return [
        "SHIELD_TRACK,1.25,0,100",
        "SHIELD_TRACK,1.25,1,95",
        "SHIELD_MSCKF_BEGIN,1.25,3",
        "SHIELD_NIS,1.25,3,2.1,7.8,1",
        "SHIELD_NIS,1.25,3,9.1,7.8,0",
        "SHIELD_MSCKF_UPDATE,1.25,1,3",
        "SHIELD_TRACK,1.5,0,0",
        "SHIELD_TRACK,1.5,1,0",
        "SHIELD_MSCKF_BEGIN,1.5,0",
    ]


def test_distinguishes_zero_tracks_no_update_and_rejected_nis():
    tracks, updates = parse(rows())
    assert tracks[1_500_000_000, 0] == 0
    assert updates[1_500_000_000]["update"] is None
    assert updates[1_250_000_000]["nis"][1][3] == 0
    assert timestamp_ns("1403636579.123456789") == 1403636579123456789


@pytest.mark.parametrize("index,replacement", [
    (4, "SHIELD_NIS,1.25,3,9.1,7.8,1"),
    (4, "SHIELD_NIS,1.25,3,nan,7.8,0"),
    (4, "SHIELD_NIS,1.26,3,9.1,7.8,0"),
    (5, "SHIELD_MSCKF_UPDATE,1.25,2,3"),
    (7, "SHIELD_TRACK,1.25,1,0"),
])
def test_bad_provenance_or_numeric_gate_fails_closed(index, replacement):
    lines = rows()
    lines[index] = replacement
    with pytest.raises(ValueError):
        parse(lines)


def test_partial_camera_opt_in_preserves_missing_and_observed_zero():
    lines = rows()
    del lines[6]
    with pytest.raises(ValueError, match="incomplete stereo"):
        parse(lines)
    tracks, updates = parse(lines, allow_partial_camera=True)
    assert (1_500_000_000, 0) not in tracks
    assert tracks[1_500_000_000, 1] == 0
    assert updates[1_500_000_000]["update"] is None
