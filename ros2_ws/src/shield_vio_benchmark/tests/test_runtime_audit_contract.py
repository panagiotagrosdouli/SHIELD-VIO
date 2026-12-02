from pathlib import Path


def test_runtime_audit_checks_measurements_estimator_features_and_tf() -> None:
    source = Path(__file__).parents[1] / "shield_vio_benchmark" / "check_estimator_runtime.py"
    audit = source.read_text(encoding="utf-8")
    for invariant in (
        "imu_raw", "left_raw", "right_raw", "wheel_odom", "odometry", "health",
        "features", "diagnostics", "tf_messages", "camera_imu_lag_s",
        "covariance_min_eigenvalue", "max_source_timestamp_ns",
    ):
        assert invariant in audit
