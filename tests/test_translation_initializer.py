"""Synthetic translation initialization regression tests."""
import numpy as np
import pytest
from scipy.spatial.transform import Rotation

from shield_vio.estimation.translation_initializer import (
    TranslationFit,
    assess_translation_fit,
    fit_translation,
)


def test_translation_recovery_and_degeneracy() -> None:
    rng = np.random.default_rng(42)
    times = np.arange(61) * 0.05
    velocity = np.array([0.3, -0.2, 0.1])
    gravity = np.array([0.0, 0.0, -9.81])
    bias = np.array([0.1, -0.05, 0.08])
    accel = rng.normal(size=(60, 3))
    varied = Rotation.from_rotvec(rng.normal(size=(60, 3))).as_matrix()
    for rotations, observable in [(varied, True), (np.repeat(np.eye(3)[None], 60, axis=0), False)]:
        positions = [np.zeros(3)]
        v = velocity.copy()
        for k, dt in enumerate(np.diff(times)):
            world_accel = rotations[k] @ (accel[k] - bias) + gravity
            positions.append(positions[-1] + v * dt + 0.5 * world_accel * dt**2)
            v += world_accel * dt
        fit = fit_translation(times, np.array(positions), rotations, accel)
        assert fit.position_rmse_m < 1e-10
        if observable:
            assert fit.rank == 9
            np.testing.assert_allclose(fit.velocity_mps, velocity, atol=1e-9)
            np.testing.assert_allclose(fit.gravity_mps2, gravity, atol=1e-9)
            np.testing.assert_allclose(fit.accel_bias_mps2, bias, atol=1e-9)
        else:
            assert fit.rank < 9


def test_gravity_constrained_fit() -> None:
    rng = np.random.default_rng(17)
    times = np.arange(81) * 0.05
    gravity = np.array([0.0, 0.0, -9.81])
    bias = np.array([0.12, -0.07, 0.03])
    velocity = np.array([0.4, 0.1, -0.2])
    accel = rng.normal(size=(80, 3))
    varied = Rotation.from_rotvec(rng.normal(size=(80, 3))).as_matrix()
    for rotations, expected_rank in [
        (varied, 8), (np.repeat(np.eye(3)[None], 80, axis=0), 6),
    ]:
        positions = [np.zeros(3)]
        v = velocity.copy()
        for k, dt in enumerate(np.diff(times)):
            world_accel = rotations[k] @ (accel[k] - bias) + gravity
            positions.append(positions[-1] + v * dt + 0.5 * world_accel * dt**2)
            v += world_accel * dt
        fit = fit_translation(
            times, np.array(positions), rotations, accel,
            gravity_magnitude_mps2=9.81,
        )
        assert fit.gravity_constrained
        assert fit.solver_success
        assert fit.rank == expected_rank
        np.testing.assert_allclose(np.linalg.norm(fit.gravity_mps2), 9.81, atol=1e-6)
        assert fit.position_rmse_m < 1e-6
        if expected_rank == 8:
            np.testing.assert_allclose(fit.velocity_mps, velocity, atol=1e-6)
            np.testing.assert_allclose(fit.gravity_mps2, gravity, atol=1e-6)
            np.testing.assert_allclose(fit.accel_bias_mps2, bias, atol=1e-6)


@pytest.mark.parametrize(
    ("rank", "gravity", "speed", "bias", "rmse", "expected"),
    [
        (8, 9.81, 1, 0.1, 0.001, "accepted_local_screen"),
        (6, 9.81, 1, 0.1, 0.001, "insufficient_sensitivity"),
        (8, 8.0, 1, 0.1, 0.001, "gravity_magnitude"),
        (8, 9.81, 20, 0.1, 0.001, "speed_limit"),
        (8, 9.81, 1, 3, 0.001, "accel_bias_limit"),
        (8, 9.81, 1, 0.1, 0.5, "excessive_residual"),
        (8, 9.81, 1, 0.1, np.nan, "invalid_fit"),
    ],
)
def test_translation_acceptance(rank, gravity, speed, bias, rmse, expected) -> None:
    fit = TranslationFit(
        np.array([speed, 0, 0]), np.array([0, 0, -gravity]),
        np.array([bias, 0, 0]), np.ones(8), rank, rmse, True, True,
    )
    accepted, reason = assess_translation_fit(
        fit, min_singular_value=0.1, max_condition_number=10,
        max_position_rmse_m=0.01, max_speed_mps=5, max_accel_bias_mps2=1,
    )
    assert reason == expected
    assert accepted == (expected == "accepted_local_screen")
