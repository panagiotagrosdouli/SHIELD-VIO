"""Lifecycle-managed ROS 2 node for the internal stereo ESKF research backend."""
from __future__ import annotations

import numpy as np

import rclpy
from cv_bridge import CvBridge
from diagnostic_msgs.msg import DiagnosticArray, DiagnosticStatus, KeyValue
from geometry_msgs.msg import TransformStamped
from nav_msgs.msg import Odometry
from rclpy.lifecycle import LifecycleNode, LifecycleState, TransitionCallbackReturn
from rclpy.qos import qos_profile_sensor_data
from rclpy.time import Time
from sensor_msgs.msg import Image, Imu
from message_filters import ApproximateTimeSynchronizer, Subscriber
from tf2_ros import TransformBroadcaster

from shield_vio_interfaces.msg import EstimatorHealth
from shield_vio_interfaces.srv import ResetEstimator
from .core import StereoEstimatorCore


class StereoEskfNode(LifecycleNode):
    def __init__(self) -> None:
        super().__init__("shield_vio_estimator")
        self._active = False
        self._core: StereoEstimatorCore | None = None
        self._bridge = CvBridge()
        self._imu_sub = None
        self._left_sub = None
        self._right_sub = None
        self._stereo_sync = None
        self._reset_service = None
        self._tf = None
        self._declare_parameters()

    def _declare_parameters(self) -> None:
        defaults = {
            "topics.imu": "/imu/data",
            "topics.left_image": "/stereo/left/image_raw",
            "topics.right_image": "/stereo/right/image_raw",
            "frames.odom": "odom",
            "frames.base": "base_link",
            "frames.imu": "imu_link",
            "synchronization.slop_s": 0.008,
            "synchronization.max_camera_imu_lag_s": 0.02,
            "imu.gravity_mps2": [0.0, 0.0, -9.80665],
            "imu.rotation_base_imu": np.eye(3).reshape(-1).tolist(),
            "camera.left_K": [460.0, 0.0, 320.0, 0.0, 460.0, 240.0, 0.0, 0.0, 1.0],
            "camera.right_K": [460.0, 0.0, 320.0, 0.0, 460.0, 240.0, 0.0, 0.0, 1.0],
            "camera.rotation_right_left": np.eye(3).reshape(-1).tolist(),
            "camera.translation_right_left_m": [-0.11, 0.0, 0.0],
            "camera.transform_base_camera": np.eye(4).reshape(-1).tolist(),
            "noise.accel_density": 0.08,
            "noise.gyro_density": 0.004,
            "visual.position_std_m": 0.08,
            "visual.rotation_std_rad": 0.04,
            "visual.max_features": 1000,
        }
        for name, value in defaults.items():
            self.declare_parameter(name, value)

    def on_configure(self, _state: LifecycleState) -> TransitionCallbackReturn:
        try:
            param = lambda name: self.get_parameter(name).value
            self._core = StereoEstimatorCore(
                left_camera_matrix=np.asarray(param("camera.left_K"), dtype=float).reshape(3, 3),
                right_camera_matrix=np.asarray(param("camera.right_K"), dtype=float).reshape(3, 3),
                rotation_right_left=np.asarray(param("camera.rotation_right_left"), dtype=float).reshape(3, 3),
                translation_right_left_m=np.asarray(param("camera.translation_right_left_m"), dtype=float),
                transform_base_camera=np.asarray(param("camera.transform_base_camera"), dtype=float).reshape(4, 4),
                rotation_base_imu=np.asarray(param("imu.rotation_base_imu"), dtype=float).reshape(3, 3),
                gravity_mps2=np.asarray(param("imu.gravity_mps2"), dtype=float),
                accel_noise_density=float(param("noise.accel_density")),
                gyro_noise_density=float(param("noise.gyro_density")),
                position_std_m=float(param("visual.position_std_m")),
                rotation_std_rad=float(param("visual.rotation_std_rad")),
                max_camera_imu_lag_s=float(param("synchronization.max_camera_imu_lag_s")),
                max_features=int(param("visual.max_features")),
            )

            self._odom_pub = self.create_lifecycle_publisher(Odometry, "/shield_vio/odometry", 10)
            self._health_pub = self.create_lifecycle_publisher(EstimatorHealth, "/shield_vio/estimator_health", 10)
            self._diagnostics_pub = self.create_lifecycle_publisher(DiagnosticArray, "/diagnostics", 10)
            self._tf = TransformBroadcaster(self)
            self._imu_sub = self.create_subscription(
                Imu, str(param("topics.imu")), self._on_imu, qos_profile_sensor_data
            )
            self._left_sub = Subscriber(
                self, Image, str(param("topics.left_image")), qos_profile=qos_profile_sensor_data
            )
            self._right_sub = Subscriber(
                self, Image, str(param("topics.right_image")), qos_profile=qos_profile_sensor_data
            )
            self._stereo_sync = ApproximateTimeSynchronizer(
                [self._left_sub, self._right_sub],
                queue_size=10,
                slop=float(param("synchronization.slop_s")),
                allow_headerless=False,
            )
            self._stereo_sync.registerCallback(self._on_stereo)
            self._reset_service = self.create_service(
                ResetEstimator, "/shield_vio/reset_estimator", self._on_reset
            )
            self.get_logger().info("configured stereo ESKF; awaiting activation and sensor data")
            return TransitionCallbackReturn.SUCCESS
        except Exception as exc:  # Fail configure instead of publishing malformed state.
            self.get_logger().error(f"estimator configuration failed: {exc}")
            return TransitionCallbackReturn.FAILURE

    def on_activate(self, _state: LifecycleState) -> TransitionCallbackReturn:
        self._odom_pub.on_activate()
        self._health_pub.on_activate()
        self._diagnostics_pub.on_activate()
        self._active = True
        return TransitionCallbackReturn.SUCCESS

    def on_deactivate(self, _state: LifecycleState) -> TransitionCallbackReturn:
        self._active = False
        self._odom_pub.on_deactivate()
        self._health_pub.on_deactivate()
        self._diagnostics_pub.on_deactivate()
        return TransitionCallbackReturn.SUCCESS

    def on_cleanup(self, _state: LifecycleState) -> TransitionCallbackReturn:
        self._active = False
        self._core = None
        self._imu_sub = self._left_sub = self._right_sub = None
        self._stereo_sync = None
        self._reset_service = None
        self._tf = None
        return TransitionCallbackReturn.SUCCESS

    def _on_imu(self, msg: Imu) -> None:
        if self._core is None:
            return
        stamp_ns = _stamp_ns(msg.header.stamp)
        try:
            self._core.add_imu(
                stamp_ns,
                np.array([msg.linear_acceleration.x, msg.linear_acceleration.y, msg.linear_acceleration.z]),
                np.array([msg.angular_velocity.x, msg.angular_velocity.y, msg.angular_velocity.z]),
            )
        except ValueError as exc:
            self.get_logger().warning(f"discarding IMU sample: {exc}")

    def _on_stereo(self, left: Image, right: Image) -> None:
        if not self._active or self._core is None:
            return
        left_ns, right_ns = _stamp_ns(left.header.stamp), _stamp_ns(right.header.stamp)
        if abs(left_ns - right_ns) > int(float(self.get_parameter("synchronization.slop_s").value) * 1e9):
            self.get_logger().warning("stereo pair exceeded configured timestamp slop")
            return
        try:
            left_array = self._bridge.imgmsg_to_cv2(left, desired_encoding="mono8")
            right_array = self._bridge.imgmsg_to_cv2(right, desired_encoding="mono8")
            result = self._core.process_stereo(left_ns, left_array, right_array)
            if result.state is None:
                return
            if self._active:
                self._publish(result)
        except Exception as exc:
            self.get_logger().error(f"stereo estimator update rejected: {exc}")

    def _publish(self, result) -> None:
        state = result.state
        now = Time(nanoseconds=result.timestamp_ns).to_msg()
        odom = Odometry()
        odom.header.stamp = now
        odom.header.frame_id = str(self.get_parameter("frames.odom").value)
        odom.child_frame_id = str(self.get_parameter("frames.base").value)
        odom.pose.pose.position.x, odom.pose.pose.position.y, odom.pose.pose.position.z = map(float, state.position)
        odom.pose.pose.orientation.w = float(state.orientation_wxyz[0])
        odom.pose.pose.orientation.x = float(state.orientation_wxyz[1])
        odom.pose.pose.orientation.y = float(state.orientation_wxyz[2])
        odom.pose.pose.orientation.z = float(state.orientation_wxyz[3])
        odom.twist.twist.linear.x, odom.twist.twist.linear.y, odom.twist.twist.linear.z = map(float, state.velocity)
        pose_indices = [0, 1, 2, 6, 7, 8]
        pose_covariance = state.covariance[np.ix_(pose_indices, pose_indices)]
        odom.pose.covariance = pose_covariance.reshape(-1).tolist()
        twist_indices = [3, 4, 5]
        twist_covariance = np.eye(6) * 1e3
        twist_covariance[:3, :3] = state.covariance[np.ix_(twist_indices, twist_indices)]
        odom.twist.covariance = twist_covariance.reshape(-1).tolist()
        self._odom_pub.publish(odom)

        transform = TransformStamped()
        transform.header = odom.header
        transform.child_frame_id = odom.child_frame_id
        transform.transform.translation.x = odom.pose.pose.position.x
        transform.transform.translation.y = odom.pose.pose.position.y
        transform.transform.translation.z = odom.pose.pose.position.z
        transform.transform.rotation = odom.pose.pose.orientation
        self._tf.sendTransform(transform)

        msg = EstimatorHealth()
        msg.header = odom.header
        msg.initialized = True
        msg.tracking_status = EstimatorHealth.TRACKING_OK if result.visual_update_available else EstimatorHealth.TRACKING_DEGRADED
        msg.propagated_imu_samples = int(result.health.propagated_imu_samples)
        msg.covariance_trace = float(result.health.covariance_trace)
        msg.covariance_condition_number = float(result.health.covariance_condition_number)
        msg.covariance_min_eigenvalue = float(result.health.covariance_min_eigenvalue or 0.0)
        msg.covariance_symmetry_error = float(result.health.covariance_symmetry_error or 0.0)
        msg.innovation_nis_valid = result.health.innovation_nis is not None
        msg.innovation_nis = float(result.health.innovation_nis or 0.0)
        msg.camera_imu_lag_s = float(result.camera_imu_lag_s)
        msg.accel_bias_norm_mps2 = float(np.linalg.norm(state.accel_bias))
        msg.gyro_bias_norm_rps = float(np.linalg.norm(state.gyro_bias))
        msg.visual_update_available = bool(result.visual_update_available)
        msg.detected_features = int(result.detected_features)
        msg.tracked_features = int(result.tracked_features)
        msg.correspondence_count = int(result.correspondence_count)
        msg.inlier_count = int(result.inlier_count)
        msg.inlier_ratio = float(result.inlier_ratio)
        msg.reprojection_rmse_px = float(result.reprojection_rmse_px)
        msg.backend = "correlation_aware_eskf/stereo_pnp"
        msg.status_message = str(result.status_message)
        self._health_pub.publish(msg)

        array = DiagnosticArray()
        array.header = msg.header
        status = DiagnosticStatus()
        status.name = "shield_vio/estimator"
        status.hardware_id = "stereo_imu"
        status.level = DiagnosticStatus.OK if result.visual_update_available else DiagnosticStatus.WARN
        status.message = msg.status_message
        status.values = [
            KeyValue(key="covariance_trace", value=str(msg.covariance_trace)),
            KeyValue(key="innovation_nis", value=str(msg.innovation_nis) if msg.innovation_nis_valid else ""),
            KeyValue(key="camera_imu_lag_s", value=str(msg.camera_imu_lag_s)),
            KeyValue(key="inlier_ratio", value=str(msg.inlier_ratio)),
        ]
        array.status = [status]
        self._diagnostics_pub.publish(array)

    def _on_reset(self, request: ResetEstimator.Request, response: ResetEstimator.Response):
        if self._core is None:
            response.success = False
            response.message = "estimator is not configured"
            return response
        try:
            self._core.reset(reset_biases=bool(request.reset_biases))
            response.success = True
            response.message = "pose origin reset; previous trajectory continuity is broken"
        except Exception as exc:
            response.success = False
            response.message = str(exc)
        return response


def _stamp_ns(stamp) -> int:
    return int(stamp.sec) * 1_000_000_000 + int(stamp.nanosec)


def main(args=None) -> None:
    rclpy.init(args=args)
    node = StereoEskfNode()
    try:
        rclpy.spin(node)
    finally:
        node.destroy_node()
        rclpy.shutdown()
