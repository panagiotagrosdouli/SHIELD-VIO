from shield_vio.ros2.slam_evidence import summarize


def test_no_map_without_geometry():
    result = summarize(set(range(20)), {(1, 20)}, set(range(20)), 0)
    assert not result["mapping_observed"]
    assert result["loop_closure_reported"]
    assert not result["accuracy_validated"]


def test_map_does_not_imply_loop_closure():
    result = summarize(set(range(20)), set(), set(range(20)), 500)
    assert result["mapping_observed"]
    assert not result["loop_closure_reported"]
    assert not result["physical_safety_validated"]
