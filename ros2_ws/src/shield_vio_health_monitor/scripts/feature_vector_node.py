#!/usr/bin/env python3
"""Publish the canonical causal health feature vector online."""
from __future__ import annotations

import rclpy
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data

from shield_vio_interfaces.msg import EstimatorHealth, FeatureVector
from shield_vio.ros2.runtime import CausalHealthFeatureBuilder


class FeatureVectorNode(Node):
    def __init__(self) -> None:
        super().__init__("shield_vio_feature_vector")
        history_s = float(self.declare_parameter("history_seconds", 1.0).value)
        health_topic = str(self.declare_parameter("health_topic", "/shield_vio/estimator_health").value)
        output_topic = str(self.declare_parameter("feature_topic", "/shield_vio/health_features").value)
        self.builder = CausalHealthFeatureBuilder(history_s)
        self.publisher = self.create_publisher(FeatureVector, output_topic, 10)
        self.subscription = self.create_subscription(
            EstimatorHealth, health_topic, self.on_health, qos_profile_sensor_data
        )

    def on_health(self, msg: EstimatorHealth) -> None:
        row = {
            "timestamp_ns": msg.header.stamp.sec * 1_000_000_000 + msg.header.stamp.nanosec,
            "covariance_trace": msg.covariance_trace,
            "covariance_condition_number": msg.covariance_condition_number,
            "innovation_nis": msg.innovation_nis if msg.innovation_nis_valid else None,
            "tracking_status": {
                EstimatorHealth.TRACKING_OK: "tracking",
                EstimatorHealth.TRACKING_DEGRADED: "degraded",
                EstimatorHealth.TRACKING_LOST: "lost",
            }.get(msg.tracking_status, "unknown"),
            "visual_update_available": msg.visual_update_available,
            "detected_features": msg.detected_features,
            "tracked_features": msg.tracked_features,
            "correspondence_count": msg.correspondence_count,
            "inlier_count": msg.inlier_count,
            "inlier_ratio": msg.inlier_ratio,
        }
        try:
            result = self.builder.append(row)
        except (ValueError, RuntimeError) as exc:
            self.get_logger().error(f"health feature row rejected: {exc}")
            return
        if result is None:
            return
        timestamp_ns, values = result
        features = FeatureVector()
        features.header = msg.header
        features.feature_names = list(self.builder.feature_names)
        features.values = values.tolist()
        features.max_source_timestamp_ns = timestamp_ns
        features.causal = True
        self.publisher.publish(features)


def main(args=None) -> None:
    rclpy.init(args=args)
    node = FeatureVectorNode()
    try:
        rclpy.spin(node)
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
