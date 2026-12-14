from shield_vio.ros2.mission_policy import Supervisor, fault_at, obstacle_target


def test_matched_fault_clock_and_dynamic_obstacle():
    assert fault_at(24.99) == "none"
    assert fault_at(25) == "camera_blackout"
    assert fault_at(30) == "none"
    assert fault_at(55) == "gyro_bias"
    assert fault_at(65) == "none"
    assert obstacle_target(0) != obstacle_target(12)


def test_shield_hold_recovery_and_common_collision_guard():
    s, b = Supervisor(True), Supervisor(False)
    assert s.step(0, (.2, 0.), True, False, True, 1.)[:2] == (0., 0.)
    assert b.step(0, (.2, 0.), True, False, True, 1.)[:2] == (.15, 0.)
    assert s.step(1, (.2, 0.), True, True, True, .1)[2] == "RECOVERY_DWELL"
    assert s.step(3, (.2, 0.), True, True, True, .5)[2] == "SLOW"
    for policy in (s, b):
        assert policy.step(4, (.1, 0.), False, True, True, 0.)[:2] == (0., 0.)
