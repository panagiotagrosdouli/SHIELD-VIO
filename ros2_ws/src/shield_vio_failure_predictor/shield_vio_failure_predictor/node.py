"""Lifecycle node loading only integrity-checked, frozen development predictors."""
from __future__ import annotations

import hashlib
from pathlib import Path

import numpy as np
import yaml
import rclpy
from rclpy.lifecycle import LifecycleNode, LifecycleState, TransitionCallbackReturn
from rclpy.qos import qos_profile_sensor_data

from shield_vio_interfaces.msg import FailureRisk, FeatureVector
from shield_vio.experiments.frozen_predictor import FrozenPredictor


class FailurePredictorNode(LifecycleNode):
    def __init__(self) -> None:
        super().__init__("shield_vio_failure_predictor")
        self._active = False
        self._predictors: list[tuple[float, FrozenPredictor]] = []
        self._model_set_id = ""
        self.declare_parameter("model_set_yaml", "")
        self.declare_parameter("feature_topic", "/shield_vio/health_features")
        self.declare_parameter("risk_topic", "/shield_vio/failure_risk")
        self.declare_parameter("expected_feature_source_causal", True)

    def on_configure(self, _state: LifecycleState) -> TransitionCallbackReturn:
        model_config = str(self.get_parameter("model_set_yaml").value)
        if not model_config:
            self.get_logger().error("model_set_yaml is required; no synthetic/untrained fallback is permitted")
            return TransitionCallbackReturn.FAILURE
        try:
            config = yaml.safe_load(Path(model_config).read_text(encoding="utf-8")) or {}
            models = config.get("models", [])
            if not isinstance(models, list) or not models:
                raise ValueError("model set must list at least one frozen predictor")
            entries = []
            identities = []
            for entry in models:
                horizon = float(entry["horizon_seconds"])
                frozen = FrozenPredictor(
                    Path(entry["root"]),
                    Path(entry["split_config"]),
                    str(entry["expected_sha256"]),
                )
                if not np.isclose(frozen.horizon_seconds, horizon, rtol=0.0, atol=1e-9):
                    raise ValueError("configured horizon does not match the sealed model manifest")
                entries.append((horizon, frozen))
                identities.append(str(entry["expected_sha256"]).lower())
            horizons = [item[0] for item in entries]
            if len(set(horizons)) != len(horizons):
                raise ValueError("model set horizons must be unique")
            self._predictors = sorted(entries, key=lambda item: item[0])
            self._model_set_id = hashlib.sha256("".join(sorted(identities)).encode()).hexdigest()
            self._publisher = self.create_lifecycle_publisher(
                FailureRisk,
                str(self.get_parameter("risk_topic").value),
                10,
            )
            self._subscription = self.create_subscription(
                FeatureVector,
                str(self.get_parameter("feature_topic").value),
                self._on_features,
                qos_profile_sensor_data,
            )
            return TransitionCallbackReturn.SUCCESS
        except Exception as exc:
            self.get_logger().error(f"frozen predictor configuration rejected: {exc}")
            return TransitionCallbackReturn.FAILURE

    def on_activate(self, _state: LifecycleState) -> TransitionCallbackReturn:
        self._publisher.on_activate()
        self._active = True
        return TransitionCallbackReturn.SUCCESS

    def on_deactivate(self, _state: LifecycleState) -> TransitionCallbackReturn:
        self._active = False
        self._publisher.on_deactivate()
        return TransitionCallbackReturn.SUCCESS

    def on_cleanup(self, _state: LifecycleState) -> TransitionCallbackReturn:
        self._active = False
        self._subscription = None
        self._publisher = None
        self._predictors = []
        return TransitionCallbackReturn.SUCCESS

    def _on_features(self, msg: FeatureVector) -> None:
        output = FailureRisk()
        output.header = msg.header
        output.model_set_id = self._model_set_id
        output.horizons_s = [horizon for horizon, _ in self._predictors]
        output.thresholds = [float(model.threshold) for _, model in self._predictors]
        output.valid = False
        output.calibrated = False
        if not self._active:
            return
        timestamp_ns = msg.header.stamp.sec * 1_000_000_000 + msg.header.stamp.nanosec
        if (
            not msg.causal
            or msg.max_source_timestamp_ns > timestamp_ns
            or len(msg.feature_names) != len(msg.values)
            or not msg.feature_names
        ):
            output.status_message = "feature vector failed causal/schema integrity checks"
            self._publisher.publish(output)
            return
        names = tuple(msg.feature_names)
        values = np.asarray(msg.values, dtype=float)
        if not np.all(np.isfinite(values)):
            output.status_message = "feature vector contains non-finite values"
            self._publisher.publish(output)
            return
        raw_probabilities = []
        calibrated_probabilities = []
        try:
            for _, model in self._predictors:
                indices = [names.index(name) for name in model.feature_names]
                raw, calibrated, _alerts = model.predict(
                    values[indices].reshape(1, -1), model.feature_names
                )
                raw_probabilities.append(float(raw[0]))
                calibrated_probabilities.append(float(calibrated[0]))
        except (ValueError, IndexError) as exc:
            output.status_message = f"frozen model feature schema mismatch: {exc}"
            self._publisher.publish(output)
            return
        output.raw_probabilities = raw_probabilities
        output.calibrated_probabilities = calibrated_probabilities
        output.valid = True
        output.calibrated = True
        output.status_message = "sealed development predictors applied without fitting"
        self._publisher.publish(output)


def main(args=None) -> None:
    rclpy.init(args=args)
    node = FailurePredictorNode()
    try:
        rclpy.spin(node)
    finally:
        node.destroy_node()
        rclpy.shutdown()
