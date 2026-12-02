"""Wait for real ROS topics and report observed message counts (never synthesize data)."""
from __future__ import annotations

import argparse
import time

import rclpy
from nav_msgs.msg import Odometry
from sensor_msgs.msg import Image, Imu, LaserScan
from shield_vio_interfaces.msg import EstimatorHealth, FailureRisk, SupervisorState


def main(args=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--timeout-s', type=float, default=30.0)
    parser.add_argument('--require-calibrated-risk', action='store_true')
    options, ros_args = parser.parse_known_args(args)
    if options.timeout_s <= 0:
        parser.error('--timeout-s must be positive')
    rclpy.init(args=ros_args)
    node = rclpy.create_node('shield_vio_stack_topic_audit')
    counts = {name: 0 for name in ('imu', 'left', 'right', 'scan', 'odometry', 'health', 'risk', 'supervisor')}
    calibrated_risk = {'seen': False}
    node.create_subscription(Imu, '/shield_vio/degraded/imu', lambda _: counts.__setitem__('imu', counts['imu'] + 1), 10)
    node.create_subscription(Image, '/shield_vio/degraded/left/image_raw', lambda _: counts.__setitem__('left', counts['left'] + 1), 10)
    node.create_subscription(Image, '/shield_vio/degraded/right/image_raw', lambda _: counts.__setitem__('right', counts['right'] + 1), 10)
    node.create_subscription(LaserScan, '/scan', lambda _: counts.__setitem__('scan', counts['scan'] + 1), 10)
    node.create_subscription(Odometry, '/shield_vio/odometry', lambda _: counts.__setitem__('odometry', counts['odometry'] + 1), 10)
    node.create_subscription(EstimatorHealth, '/shield_vio/estimator_health', lambda _: counts.__setitem__('health', counts['health'] + 1), 10)
    def risk_cb(msg):
        counts['risk'] += 1
        calibrated_risk['seen'] |= bool(msg.valid and msg.calibrated)
    node.create_subscription(FailureRisk, '/shield_vio/failure_risk', risk_cb, 10)
    node.create_subscription(SupervisorState, '/shield_vio/supervisor_state', lambda _: counts.__setitem__('supervisor', counts['supervisor'] + 1), 10)
    deadline = time.monotonic() + options.timeout_s
    required = ('imu', 'left', 'right', 'scan', 'odometry', 'health', 'supervisor')
    try:
        while rclpy.ok() and time.monotonic() < deadline:
            rclpy.spin_once(node, timeout_sec=0.1)
            if all(counts[key] > 0 for key in required) and counts['risk'] > 0 and (calibrated_risk['seen'] or not options.require_calibrated_risk):
                break
        missing = [key for key in required + ('risk',) if counts[key] == 0]
        if options.require_calibrated_risk and not calibrated_risk['seen']:
            missing.append('calibrated_risk')
        print({'observed_message_counts': counts, 'calibrated_risk_observed': calibrated_risk['seen'], 'missing': missing})
        return 1 if missing else 0
    finally:
        node.destroy_node()
        rclpy.shutdown()
