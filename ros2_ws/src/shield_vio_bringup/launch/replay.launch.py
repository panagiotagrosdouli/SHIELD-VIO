"""Dataset replay estimation path without simulation, Nav2, or result synthesis."""
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.substitutions import LaunchConfiguration, PathJoinSubstitution
from launch_ros.actions import LifecycleNode, Node
from launch_ros.substitutions import FindPackageShare


def generate_launch_description():
    model_set = LaunchConfiguration('model_set_yaml')
    estimator_cfg = PathJoinSubstitution([FindPackageShare('shield_vio_bringup'), 'config', 'replay_estimator.yaml'])
    estimator = LifecycleNode(package='shield_vio_estimator', executable='stereo_eskf', name='shield_vio_estimator', output='screen', parameters=[estimator_cfg, {'use_sim_time': True}])
    health = LifecycleNode(package='shield_vio_health_monitor', executable='health_liveness_node', name='shield_vio_health_monitor', output='screen', parameters=[{'use_sim_time': True}])
    features = Node(package='shield_vio_health_monitor', executable='feature_vector_node.py', name='shield_vio_feature_vector', output='screen', parameters=[{'use_sim_time': True}])
    predictor = LifecycleNode(package='shield_vio_failure_predictor', executable='failure_predictor', name='shield_vio_failure_predictor', output='screen', parameters=[{'model_set_yaml': model_set, 'use_sim_time': True}])
    manager = Node(package='nav2_lifecycle_manager', executable='lifecycle_manager', name='shield_vio_replay_lifecycle_manager', output='screen', parameters=[{'autostart': True, 'node_names': ['shield_vio_estimator', 'shield_vio_health_monitor', 'shield_vio_failure_predictor'], 'bond_timeout': 0.0}])
    return LaunchDescription([DeclareLaunchArgument('model_set_yaml', default_value='', description='Frozen predictor bundle; lifecycle configuration fails if omitted.'), estimator, health, features, predictor, manager])
