from shield_vio.ros2.mission_policy import OdomDivergenceGuard, Supervisor, fault_at, obstacle_target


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


def test_odom_guard_latches_on_sustained_impossible_translation():
    g = OdomDivergenceGuard()
    for i in range(31):
        g.observe(i*100_000_000, (.01*i, 0., 0.))
    assert not g.latched
    for i in range(31, 60):
        g.observe(i*100_000_000, (.30+.2*(i-30), 0., 0.))
    assert g.latched
    assert g.observe(6_000_000_000, (0., 0., 0.))
    assert Supervisor(True).step(1., (.1, 0.), True, True, True, 0., False) == (0., 0., "HOLD_DIVERGENCE")
    assert Supervisor(False).step(1., (.1, 0.), True, True, True, 0., False) == (.1, 0., "RUN")


def test_odom_guard_needs_contiguous_support_and_rejects_nonfinite():
    g = OdomDivergenceGuard()
    for i in range(20):
        g.observe(i*100_000_000, (.015*i, 0., 0.))
    assert not g.latched
    g.observe(4_000_000_000, (10., 0., 0.))
    assert g.window_speed_mps is None and not g.latched
    assert not g.observe(3_900_000_000, (100., 0., 0.))
    assert g.observe(4_100_000_000, (float("nan"), 0., 0.))


def test_odom_guard_does_not_latch_on_one_short_correction():
    g = OdomDivergenceGuard()
    for i in range(40):
        g.observe(i*100_000_000, (1. if i == 20 else 0., 0., 0.))
    assert not g.latched
