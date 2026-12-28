from shield_vio.ros2.mission_policy import Supervisor

def test_healthy_idle_dwell_and_command():
    policy = Supervisor(shield=True)
    assert policy.step(0., None, True, True, True, .1) == (0., 0., "WAIT_COMMAND")
    assert policy.step(2., None, True, True, True, .1) == (0., 0., "WAIT_COMMAND")
    assert policy.step(2.1, (.1, 0.), True, True, True, .1) == (0., 0., "RECOVERY_DWELL")
    assert policy.step(4.2, (.1, 0.), True, True, True, .1) == (.1, 0., "RUN")

def test_idle_does_not_override_safety():
    policy = Supervisor(shield=True)
    assert policy.step(0., None, False, True, True, .1) == (0., 0., "INDEPENDENT_STOP")
    assert policy.step(1., None, True, False, True, .1) == (0., 0., "HOLD_RELOCALIZE")
    assert policy.step(2., None, True, True, True, .1, odom_consistent=False) == (0., 0., "HOLD_DIVERGENCE")
