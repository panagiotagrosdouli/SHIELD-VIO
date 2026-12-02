"""ROS 2 sensor degradation relay for camera and IMU topics."""
from __future__ import annotations

import copy

import numpy as np
import rclpy
from cv_bridge import CvBridge
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import Image, Imu

from shield_vio.ros2.runtime import DegradationConfig, SensorDegrader


class SensorDegradationNode(Node):
    def __init__(self) -> None:
        super().__init__("shield_vio_sensor_degradation")
        self.declare_parameter("seed", 0)
        scenario_name = str(self.declare_parameter("scenario_name", "custom").value)
        defaults = {
            "camera_dropout_probability": 0.0,
            "camera_brightness_scale": 1.0,
            "camera_gamma": 1.0,
            "camera_contrast_scale": 1.0,
            "camera_texture_scale": 1.0,
            "camera_motion_blur_px": 0,
            "camera_noise_std_px": 0.0,
            "camera_timestamp_offset_ns": 0,
            "accel_bias_mps2": [0.0, 0.0, 0.0],
            "gyro_bias_rps": [0.0, 0.0, 0.0],
            "accel_noise_std_mps2": 0.0,
            "gyro_noise_std_rps": 0.0,
            "imu_dropout_probability": 0.0,
            "timestamp_offset_ns": 0,
        }
        values = {key: self.declare_parameter(key, value).value for key, value in defaults.items()}
        self.config = DegradationConfig(**values)
        seed = int(self.get_parameter("seed").value)
        self.bridge = CvBridge()
        image_inputs = self.declare_parameter(
            "image_inputs", ["/stereo/left/image_raw", "/stereo/right/image_raw"]
        ).value
        image_outputs = self.declare_parameter(
            "image_outputs",
            ["/shield_vio/degraded/left/image_raw", "/shield_vio/degraded/right/image_raw"],
        ).value
        if len(image_inputs) != len(image_outputs) or not image_inputs:
            raise ValueError("image_inputs and image_outputs must be non-empty equal-length lists")
        self._image_degraders = [
            SensorDegrader(self.config, seed + index) for index in range(len(image_inputs))
        ]
        self._imu_degrader = SensorDegrader(self.config, seed + 1_000_003)
        self._image_pubs = [self.create_publisher(Image, name, 5) for name in image_outputs]
        self._image_subs = [
            self.create_subscription(
                Image,
                name,
                lambda msg, index=index: self._on_image(msg, index),
                qos_profile_sensor_data,
            )
            for index, name in enumerate(image_inputs)
        ]
        imu_input = str(self.declare_parameter("imu_input", "/imu/raw").value)
        imu_output = str(self.declare_parameter("imu_output", "/shield_vio/degraded/imu").value)
        self._imu_pub = self.create_publisher(Imu, imu_output, qos_profile_sensor_data)
        self._imu_sub = self.create_subscription(
            Imu, imu_input, self._on_imu, qos_profile_sensor_data
        )
        self.get_logger().info(
            f"sensor degradation relay active for scenario={scenario_name}, seed={self.get_parameter('seed').value}; "
            "record the full ROS parameter dump with every run"
        )

    def _on_image(self, msg: Image, index: int) -> None:
        timestamp_ns = msg.header.stamp.sec * 1_000_000_000 + msg.header.stamp.nanosec
        try:
            image = self.bridge.imgmsg_to_cv2(msg, desired_encoding="passthrough")
            result = self._image_degraders[index].image_record(timestamp_ns, image)
            if result is None:
                return
            shifted_ns, degraded = result
            output = self.bridge.cv2_to_imgmsg(degraded, encoding=msg.encoding)
            output.header = copy.deepcopy(msg.header)
            output.header.stamp.sec, output.header.stamp.nanosec = divmod(shifted_ns, 1_000_000_000)
            self._image_pubs[index].publish(output)
        except Exception as exc:
            self.get_logger().error(f"camera degradation failed: {exc}")

    def _on_imu(self, msg: Imu) -> None:
        timestamp_ns = msg.header.stamp.sec * 1_000_000_000 + msg.header.stamp.nanosec
        try:
            result = self._imu_degrader.imu(
                timestamp_ns,
                np.array([msg.linear_acceleration.x, msg.linear_acceleration.y, msg.linear_acceleration.z]),
                np.array([msg.angular_velocity.x, msg.angular_velocity.y, msg.angular_velocity.z]),
            )
            if result is None:
                return
            shifted_ns, acceleration, gyro = result
            output = copy.deepcopy(msg)
            output.header.stamp.sec, output.header.stamp.nanosec = divmod(shifted_ns, 1_000_000_000)
            output.linear_acceleration.x, output.linear_acceleration.y, output.linear_acceleration.z = map(float, acceleration)
            output.angular_velocity.x, output.angular_velocity.y, output.angular_velocity.z = map(float, gyro)
            self._imu_pub.publish(output)
        except Exception as exc:
            self.get_logger().error(f"IMU degradation failed: {exc}")


def main(args=None) -> None:
    rclpy.init(args=args)
    node = SensorDegradationNode()
    try:
        rclpy.spin(node)
    finally:
        node.destroy_node()
        rclpy.shutdown()
