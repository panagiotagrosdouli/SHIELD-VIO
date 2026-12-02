import pytest


def test_predictor_fails_configuration_without_a_sealed_model() -> None:
    rclpy = pytest.importorskip("rclpy")
    from rclpy.lifecycle import TransitionCallbackReturn

    from shield_vio_failure_predictor.node import FailurePredictorNode

    rclpy.init()
    node = FailurePredictorNode()
    try:
        result = node.on_configure(None)
        assert result == TransitionCallbackReturn.FAILURE
    finally:
        node.destroy_node()
        rclpy.shutdown()
