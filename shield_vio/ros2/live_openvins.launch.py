"""Run the actual OpenVINS ROS 2 subscriber, not an offline estimator replay."""
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def generate_launch_description():
    return LaunchDescription([
        DeclareLaunchArgument("config"),
        Node(package="ov_msckf", executable="run_subscribe_msckf", namespace="ov_msckf",
             output="screen", parameters=[{
                 "config_path": LaunchConfiguration("config"),
                 "use_sim_time": True, "use_stereo": True, "max_cameras": 2,
                 "publish_global_to_imu_tf": False, "publish_calibration_tf": False,
             }]),
    ])
