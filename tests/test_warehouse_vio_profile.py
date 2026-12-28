from shield_vio.ros2.simulation_profiles import (
    WAREHOUSE_GOALS,
    goal_route,
    validate_options,
)


def test_warehouse_route_is_estimated_pose_relative():
    assert goal_route("warehouse") == WAREHOUSE_GOALS
    assert len(WAREHOUSE_GOALS) == 10
    assert goal_route("warehouse", smoke=True) == ((1.0, 0.0, 0.0),)


def test_warehouse_profile_accepts_live_clean_and_fault_missions():
    validate_options("warehouse", "clean", "combined", "moving")
    validate_options("warehouse", "fault", "combined", "moving")


def test_warehouse_profile_rejects_unregistered_variants():
    try:
        validate_options("warehouse", "fault", "camera", "moving")
    except ValueError:
        pass
    else:
        raise AssertionError("warehouse must use the registered combined fault profile")
