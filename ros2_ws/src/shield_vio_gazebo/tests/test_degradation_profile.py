import numpy as np

from shield_vio.ros2.runtime import DegradationConfig, SensorDegrader


def test_seeded_degradation_is_repeatable_and_applies_imu_bias() -> None:
    config = DegradationConfig(accel_bias_mps2=(0.1, 0.0, 0.0), gyro_bias_rps=(0.0, 0.02, 0.0))
    first = SensorDegrader(config, seed=13)
    second = SensorDegrader(config, seed=13)
    stamp_a, accel_a, gyro_a = first.imu(100, np.zeros(3), np.zeros(3))
    stamp_b, accel_b, gyro_b = second.imu(100, np.zeros(3), np.zeros(3))
    assert stamp_a == stamp_b == 100
    np.testing.assert_array_equal(accel_a, accel_b)
    np.testing.assert_array_equal(gyro_a, gyro_b)
    np.testing.assert_allclose(accel_a, [0.1, 0.0, 0.0])
    np.testing.assert_allclose(gyro_a, [0.0, 0.02, 0.0])
