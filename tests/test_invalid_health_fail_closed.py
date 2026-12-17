from dataclasses import replace

import numpy as np
import pytest

from shield_vio.navigation.closed_loop import NavigationShield, ShieldInputs, ShieldState
from shield_vio.safety.shield import SafetyShield, ShieldAction


@pytest.mark.parametrize("field,bad", [
    ("failure_probability", np.nan), ("failure_probability", np.inf),
    ("failure_probability", -0.01), ("failure_probability", 1.01),
    ("visual_quality", np.nan), ("visual_quality", -0.1),
    ("imu_health", np.inf), ("imu_health", 1.1),
    ("covariance_trace", np.nan), ("covariance_trace", np.inf),
    ("covariance_trace", -1.0), ("shift_state", "UNKNOWN"),
])
def test_navigation_invalid_health_escalates_immediately(field, bad):
    gate = NavigationShield(dwell_steps=2)
    good = ShieldInputs(.1, .2, .9, .9)
    assert gate.update(good).state is ShieldState.NORMAL
    x = replace(good, **{field: bad})
    result = gate.update(x)
    assert result.state is ShieldState.EMERGENCY_STOP
    assert result.speed_scale == 0.
    assert "invalid" in result.reason
    assert gate.update(good).speed_scale == 0.


@pytest.mark.parametrize("risk,visual", [(np.nan,.9), (.1,np.nan), (-.1,.9), (.1,1.1),
                                         (np.inf,.9)])
def test_simple_shield_rejects_invalid_probabilities(risk, visual):
    result = SafetyShield().decide(risk, visual)
    assert result.active and result.speed_scale == 0.
    assert result.action is ShieldAction.HOVER_OR_HALT


def test_valid_nominal_and_warning_unchanged():
    assert SafetyShield().decide(.1,.9).speed_scale == 1.
    assert SafetyShield().decide(.5,.9).speed_scale == .35
    assert NavigationShield().update(ShieldInputs(.5,.2,.9,.9)).speed_scale == .45
