from shield_vio.ros2.runtime import NavigationSupervisorPolicy, ShieldLevel, SupervisorConfig


def test_missing_or_stale_prediction_holds_then_halts() -> None:
    policy = NavigationSupervisorPolicy(SupervisorConfig(stale_hold_s=0.2, stale_halt_s=0.8))
    assert policy.update([0.01], horizons_s=[1.0], age_s=0.3).level is ShieldLevel.HOLD
    decision = policy.update([0.01], horizons_s=[1.0], age_s=0.9)
    assert decision.level is ShieldLevel.HALT
    assert decision.cancel_navigation
    assert decision.speed_fraction == 0.0
