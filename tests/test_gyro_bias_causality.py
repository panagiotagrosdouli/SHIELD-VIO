"""Stationary bias estimation must depend only on the supplied prefix."""
import numpy as np

from shield_vio.backends.eskf import ESKFBackend


def test_stationary_bias_uses_only_supplied_prefix() -> None:
    bias = np.array([0.02, -0.01, 0.03])
    accel = np.tile([0.0, 0.0, 9.81], (20, 1))
    gyro = np.tile(bias, (20, 1))
    changed = gyro.copy()
    changed[10:] += 1.0
    a, b = ESKFBackend(), ESKFBackend()
    a.initialize(0)
    b.initialize(0)
    a.initialize_from_stationary_imu(accel[:10], gyro[:10], estimate_gyro_bias=True)
    b.initialize_from_stationary_imu(accel[:10], changed[:10], estimate_gyro_bias=True)
    np.testing.assert_allclose(a.snapshot().gyro_bias, bias)
    np.testing.assert_allclose(b.snapshot().gyro_bias, bias)
