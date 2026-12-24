"""Known-bias regression for experimental rotational initialization."""
import numpy as np
import pytest
from scipy.spatial.transform import Rotation

from shield_vio.estimation.gyro_bias_initializer import (
    GyroBiasFit,
    assess_gyro_bias_fit,
    fit_gyro_bias,
)


def test_recovers_constant_bias_under_varying_rotation() -> None:
    rng = np.random.default_rng(42)
    bias = np.array([0.03, -0.02, 0.04])
    edges = []
    for _ in range(12):
        rates = rng.normal(0, 0.5, (10, 3))
        dt = np.full(10, 0.005)
        visual = Rotation.identity()
        for rate, step in zip(rates, dt, strict=True):
            visual = visual * Rotation.from_rotvec(rate * step)
        edges.append((rates + bias, dt, visual.as_matrix()))
    result = fit_gyro_bias(edges)
    assert result.solver_success
    assert result.edge_count == 12
    np.testing.assert_allclose(result.bias_rps, bias, atol=1e-7)
    assert result.residual_rmse_rad < 1e-8
    assert np.min(result.jacobian_singular_values) > 0


def test_rejects_improper_visual_rotation() -> None:
    edge = (np.zeros((2, 3)), np.full(2, 0.005), np.diag([1, 1, -1]))
    with pytest.raises(ValueError, match="SO"):
        fit_gyro_bias([edge] * 3)


@pytest.mark.parametrize(
    ("singular", "bias", "rmse", "success", "expected"),
    [
        ([5, 4, 3], [0.01, 0, 0], 0.001, True, "accepted_local_screen"),
        ([5, 4, 0], [0, 0, 0], 0.001, True, "insufficient_sensitivity"),
        ([100, 4, 1], [0, 0, 0], 0.001, True, "ill_conditioned"),
        ([5, 4, 3], [0, 0, 0], 0.1, True, "excessive_residual"),
        ([5, 4, 3], [0.25, 0, 0], 0.001, True, "bias_limit"),
        ([5, 4, 3], [0, 0, 0], 0.001, False, "solver_failure"),
        ([5, 4, np.nan], [0, 0, 0], 0.001, True, "invalid_fit"),
    ],
)
def test_bias_acceptance_gate(singular, bias, rmse, success, expected) -> None:
    fit = GyroBiasFit(np.array(bias), rmse, np.array(singular), success, 12)
    accepted, reason = assess_gyro_bias_fit(
        fit, min_singular_value=1, max_condition_number=10,
        max_residual_rmse_rad=0.01, max_abs_bias_rps=0.25,
    )
    assert reason == expected
    assert accepted == (expected == "accepted_local_screen")
