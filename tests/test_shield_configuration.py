import pytest

from shield_vio.safety.shield import SafetyShield, ShieldAction


@pytest.mark.parametrize("kwargs", [
    {"warning_threshold": 0.8},
    {"critical_threshold": float("nan")},
    {"min_visual_quality": -0.1},
])
def test_invalid_thresholds(kwargs):
    with pytest.raises(ValueError):
        SafetyShield(**kwargs)


def test_runtime_invalid_configuration_halts():
    shield = SafetyShield()
    shield.warning_threshold = 0.9
    decision = shield.decide(0.0, 1.0)
    assert decision.action == ShieldAction.HOVER_OR_HALT
    assert decision.speed_scale == 0.0
