"""Synthetic translation initialization regression tests."""
import numpy as np
from scipy.spatial.transform import Rotation

from shield_vio.estimation.translation_initializer import fit_translation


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
