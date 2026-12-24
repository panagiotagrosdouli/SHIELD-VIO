"""Known-bias regression for experimental rotational initialization."""
import numpy as np
import pytest
from scipy.spatial.transform import Rotation

from shield_vio.estimation.gyro_bias_initializer import fit_gyro_bias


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
