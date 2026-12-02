"""Assert that Gazebo sensors reach the estimator and produce consistent ROS output."""
from __future__ import annotations

import argparse
import json
import math
import os
import time
from collections import defaultdict
from pathlib import Path

import rclpy
from diagnostic_msgs.msg import DiagnosticArray
from nav_msgs.msg import Odometry
from rclpy.node import Node
from rclpy.qos import DurabilityPolicy, QoSProfile, ReliabilityPolicy
from sensor_msgs.msg import Image, Imu, LaserScan
from shield_vio_interfaces.msg import EstimatorHealth, FeatureVector
from tf2_msgs.msg import TFMessage


def stamp_ns(header) -> int:
    return int(header.stamp.sec) * 1_000_000_000 + int(header.stamp.nanosec)


class RuntimeAudit(Node):
    """Collect real messages, check invariants, and emit a machine-readable record."""

    def __init__(self) -> None:
        super().__init__("shield_vio_estimator_runtime_audit")
        self.counts = defaultdict(int)
        self.last_stamp = {}
        self.errors = []
        self.frames = defaultdict(set)
        self.tf_edges = set()
        self.stamp_ranges = {}
        self.health_summary = {}
        self.odom_summary = {}
        self.feature_summary = {}
        self.diagnostic_names = set()
        self.left_stamp = None
        self.right_stamp = None
        sensor_qos = QoSProfile(depth=20, reliability=ReliabilityPolicy.BEST_EFFORT)
        tf_static_qos = QoSProfile(depth=100, durability=DurabilityPolicy.TRANSIENT_LOCAL)

        specs = (
            (Imu, "/imu/raw", "imu_raw"),
            (Imu, "/shield_vio/degraded/imu", "imu_degraded"),
            (Image, "/stereo/left/image_raw", "left_raw"),
            (Image, "/stereo/right/image_raw", "right_raw"),
            (Image, "/shield_vio/degraded/left/image_raw", "left_degraded"),
            (Image, "/shield_vio/degraded/right/image_raw", "right_degraded"),
            (LaserScan, "/scan", "scan"),
            (Odometry, "/wheel/odom", "wheel_odom"),
        )
        for msg_type, topic, key in specs:
            self.create_subscription(msg_type, topic, lambda msg, k=key: self._sensor(k, msg), sensor_qos)
        self.create_subscription(Odometry, "/shield_vio/odometry", self._odometry, 10)
        self.create_subscription(EstimatorHealth, "/shield_vio/estimator_health", self._health, 10)
        self.create_subscription(FeatureVector, "/shield_vio/health_features", self._features, 10)
        self.create_subscription(DiagnosticArray, "/diagnostics", self._diagnostics, 10)
        self.create_subscription(TFMessage, "/tf", self._tf, 100)
        self.create_subscription(TFMessage, "/tf_static", self._tf, tf_static_qos)

    def _record_stamp(self, key: str, ns: int) -> None:
        if ns <= 0:
            self.errors.append(f"{key}: zero or negative sensor timestamp")
        previous = self.last_stamp.get(key)
        if previous is not None and ns < previous:
            self.errors.append(f"{key}: non-monotonic timestamp {ns} < {previous}")
        self.last_stamp[key] = ns
        bounds = self.stamp_ranges.setdefault(key, [ns, ns])
        bounds[0] = min(bounds[0], ns)
        bounds[1] = max(bounds[1], ns)

    def _sensor(self, key: str, msg) -> None:
        self.counts[key] += 1
        header = msg.header
        ns = stamp_ns(header)
        self._record_stamp(key, ns)
        if header.frame_id:
            self.frames[key].add(header.frame_id)
        elif key in {"imu_raw", "left_raw", "right_raw", "scan"}:
            self.errors.append(f"{key}: simulator message has no frame_id")
        if isinstance(msg, Image) and (msg.width <= 0 or msg.height <= 0 or not msg.data):
            self.errors.append(f"{key}: empty image payload")
        if isinstance(msg, Imu):
            values = [msg.linear_acceleration.x, msg.linear_acceleration.y, msg.linear_acceleration.z,
                      msg.angular_velocity.x, msg.angular_velocity.y, msg.angular_velocity.z]
            if not all(math.isfinite(x) for x in values):
                self.errors.append(f"{key}: non-finite inertial sample")
        if key == "left_raw":
            self.left_stamp = ns
        elif key == "right_raw":
            self.right_stamp = ns
        if key == "wheel_odom" and (header.frame_id != "odom" or msg.child_frame_id != "base_link"):
            self.errors.append(
                f"wheel odometry frames must be odom/base_link, got {header.frame_id}/{msg.child_frame_id}"
            )
        if self.left_stamp and self.right_stamp and self.counts["left_raw"] == self.counts["right_raw"]:
            if abs(self.left_stamp - self.right_stamp) > 8_000_000:
                self.errors.append("raw stereo image stamps differ by more than configured 8 ms")

    def _odometry(self, msg: Odometry) -> None:
        self.counts["odometry"] += 1
        ns = stamp_ns(msg.header)
        self._record_stamp("odometry", ns)
        if msg.header.frame_id != "odom" or msg.child_frame_id != "base_link":
            self.errors.append(f"odometry frames must be odom/base_link, got {msg.header.frame_id}/{msg.child_frame_id}")
        values = [msg.pose.pose.position.x, msg.pose.pose.position.y, msg.pose.pose.position.z,
                  *msg.pose.covariance]
        q = msg.pose.pose.orientation
        qnorm = math.sqrt(q.x*q.x + q.y*q.y + q.z*q.z + q.w*q.w)
        if not all(math.isfinite(x) for x in values) or not math.isfinite(qnorm) or abs(qnorm - 1.0) > 1e-3:
            self.errors.append("estimator odometry contains non-finite state/covariance or invalid quaternion")
        self.odom_summary = {"stamp_ns": ns, "frame_id": msg.header.frame_id,
                             "child_frame_id": msg.child_frame_id,
                             "position_xyz": [msg.pose.pose.position.x, msg.pose.pose.position.y,
                                              msg.pose.pose.position.z], "quaternion_norm": qnorm}

    def _health(self, msg: EstimatorHealth) -> None:
        self.counts["health"] += 1
        ns = stamp_ns(msg.header)
        self._record_stamp("health", ns)
        finite = (msg.covariance_trace, msg.covariance_condition_number,
                  msg.covariance_min_eigenvalue, msg.covariance_symmetry_error,
                  msg.camera_imu_lag_s, msg.accel_bias_norm_mps2, msg.gyro_bias_norm_rps)
        if not msg.initialized or not all(math.isfinite(x) for x in finite):
            self.errors.append("estimator health is uninitialized or contains non-finite values")
        if msg.covariance_min_eigenvalue < -1e-8 or msg.covariance_symmetry_error > 1e-7:
            self.errors.append("estimator covariance fails PSD/symmetry runtime tolerance")
        if msg.camera_imu_lag_s < 0.0 or msg.camera_imu_lag_s > 0.020:
            self.errors.append(f"camera/IMU lag outside configured 20 ms bound: {msg.camera_imu_lag_s}")
        self.health_summary = {"stamp_ns": ns, "initialized": msg.initialized,
                               "tracking_status": int(msg.tracking_status), "backend": msg.backend,
                               "camera_imu_lag_s": msg.camera_imu_lag_s,
                               "covariance_min_eigenvalue": msg.covariance_min_eigenvalue,
                               "covariance_symmetry_error": msg.covariance_symmetry_error,
                               "inlier_count": msg.inlier_count}

    def _features(self, msg: FeatureVector) -> None:
        self.counts["features"] += 1
        self._record_stamp("features", stamp_ns(msg.header))
        if not msg.causal or not msg.feature_names or len(msg.values) != len(msg.feature_names):
            self.errors.append("health feature vector is non-causal, empty, or has mismatched schema")
        if not all(math.isfinite(value) for value in msg.values):
            self.errors.append("health feature vector contains non-finite values")
        if msg.max_source_timestamp_ns > stamp_ns(msg.header):
            self.errors.append("feature vector includes future-dated source data")
        self.feature_summary = {"stamp_ns": stamp_ns(msg.header), "causal": msg.causal,
                                "feature_count": len(msg.feature_names),
                                "max_source_timestamp_ns": msg.max_source_timestamp_ns}

    def _diagnostics(self, msg: DiagnosticArray) -> None:
        self.counts["diagnostics"] += 1
        self.diagnostic_names.update(status.name for status in msg.status)

    def _tf(self, msg: TFMessage) -> None:
        self.counts["tf_messages"] += len(msg.transforms)
        for transform in msg.transforms:
            self.tf_edges.add((transform.header.frame_id.lstrip("/"), transform.child_frame_id.lstrip("/")))

    def report(self) -> dict:
        # A report is also sampled during startup; missing-but-not-yet-arrived
        # TF/diagnostic data must not become a permanent error on later samples.
        errors = list(self.errors)
        expected = ("imu_raw", "imu_degraded", "left_raw", "right_raw", "left_degraded",
                    "right_degraded", "scan", "wheel_odom", "odometry", "health", "features",
                    "diagnostics", "tf_messages")
        missing = [key for key in expected if self.counts[key] == 0]
        if not {("base_link", "imu_link"), ("base_link", "stereo_left_link"),
                ("base_link", "stereo_right_link")}.issubset(self.tf_edges):
            errors.append("robot_state_publisher TF tree lacks base-to-IMU/stereo sensor transforms")
        tf_frames = {frame for edge in self.tf_edges for frame in edge}
        for key in ("imu_raw", "left_raw", "right_raw", "scan"):
            if self.frames[key] and not self.frames[key].issubset(tf_frames):
                errors.append(
                    f"{key}: sensor frame(s) {sorted(self.frames[key])} are absent from observed TF tree"
                )
        for raw, degraded in (("imu_raw", "imu_degraded"), ("left_raw", "left_degraded"),
                              ("right_raw", "right_degraded")):
            if self.frames[raw] and self.frames[degraded] and self.frames[raw] != self.frames[degraded]:
                errors.append(f"{degraded}: relay changed frame_id from source {raw}")
        if ("odom", "base_link") not in self.tf_edges:
            errors.append("estimator did not broadcast odom-to-base_link TF")
        if "shield_vio/estimator" not in self.diagnostic_names:
            errors.append("estimator diagnostic status was not observed")
        return {"observed_message_counts": dict(self.counts), "timestamp_ranges_ns": self.stamp_ranges,
                "sensor_frames": {key: sorted(value) for key, value in self.frames.items()},
                "tf_edges": sorted([list(edge) for edge in self.tf_edges]),
                "diagnostic_names": sorted(self.diagnostic_names), "odometry": self.odom_summary,
                "health": self.health_summary, "causal_features": self.feature_summary,
                "missing_streams": missing, "runtime_assertion_errors": errors,
                "passed": not missing and not errors}


def main(args=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--timeout-s", type=float, default=45.0)
    options, ros_args = parser.parse_known_args(args)
    if options.timeout_s <= 0:
        parser.error("--timeout-s must be positive")
    rclpy.init(args=ros_args)
    node = RuntimeAudit()
    deadline = time.monotonic() + options.timeout_s
    report = {}
    try:
        while rclpy.ok() and time.monotonic() < deadline:
            rclpy.spin_once(node, timeout_sec=0.1)
            report = node.report()
            if all(node.counts[key] > 0 for key in ("odometry", "health", "features")):
                break
        report = node.report()
        report["timeout_s"] = options.timeout_s
        evidence_dir = Path(os.environ.get("SHIELD_VIO_EVIDENCE_DIR", "/tmp/shield-vio-ros-evidence"))
        evidence_dir.mkdir(parents=True, exist_ok=True)
        (evidence_dir / "runtime-audit.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
        print(json.dumps(report, indent=2, sort_keys=True))
        return 0 if report["passed"] else 1
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    raise SystemExit(main())
