from shield_vio.ros2.mission_preflight import ready


def test_preflight_requires_advancing_clock_free_map_and_recent_transform():
    assert ready(2_000_000_000, 1_000_000_000, True, 1_800_000_000)
    assert not ready(0, 0, True, 0)
    assert not ready(1_100_000_000, 1_000_000_000, True, 1_100_000_000)
    assert not ready(2_000_000_000, 1_000_000_000, False, 1_800_000_000)
    assert not ready(2_000_000_000, 1_000_000_000, True, 0)
    assert not ready(3_000_000_000, 1_000_000_000, True, 1_800_000_000)
    assert not ready(2_000_000_000, 1_000_000_000, True, 3_100_000_000)
