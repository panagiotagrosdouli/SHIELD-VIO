"""Integrated Gazebo-to-Nav2 stack; trained sealed model set is required."""
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, GroupAction, IncludeLaunchDescription, SetRemap
from launch.conditions import IfCondition, UnlessCondition
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration, PathJoinSubstitution
from launch_ros.actions import LifecycleNode, Node
from launch_ros.substitutions import FindPackageShare


def generate_launch_description():
    model_set = LaunchConfiguration('model_set_yaml')
    rviz = LaunchConfiguration('rviz')
    protective = LaunchConfiguration('protective_supervisor')
    sim = PathJoinSubstitution([FindPackageShare('shield_vio_gazebo'), 'launch', 'simulation.launch.py'])
    nav = PathJoinSubstitution([FindPackageShare('shield_vio_navigation'), 'launch', 'navigation.launch.py'])
    estimator_cfg = PathJoinSubstitution([FindPackageShare('shield_vio_bringup'), 'config', 'estimator.yaml'])
    supervisor_cfg = PathJoinSubstitution([FindPackageShare('shield_vio_bringup'), 'config', 'supervisor.yaml'])
    rviz_cfg = PathJoinSubstitution([FindPackageShare('shield_vio_description'), 'rviz', 'shield_vio.rviz'])
    estimator = LifecycleNode(package='shield_vio_estimator', executable='stereo_eskf', name='shield_vio_estimator', namespace='', output='screen', parameters=[estimator_cfg, {'use_sim_time': True}])
    health = LifecycleNode(package='shield_vio_health_monitor', executable='health_liveness_node', name='shield_vio_health_monitor', namespace='', output='screen', parameters=[{'use_sim_time': True}])
    features = Node(package='shield_vio_health_monitor', executable='feature_vector_node.py', name='shield_vio_feature_vector', output='screen', parameters=[{'use_sim_time': True}], condition=IfCondition(protective))
    predictor = LifecycleNode(package='shield_vio_failure_predictor', executable='failure_predictor', name='shield_vio_failure_predictor', namespace='', output='screen', parameters=[{'model_set_yaml': model_set, 'use_sim_time': True}], condition=IfCondition(protective))
    supervisor = LifecycleNode(package='shield_vio_supervisor', executable='navigation_supervisor', name='shield_vio_supervisor', namespace='', output='screen', parameters=[supervisor_cfg, {'use_sim_time': True}], condition=IfCondition(protective))
    manager = Node(package='nav2_lifecycle_manager', executable='lifecycle_manager', name='shield_vio_lifecycle_manager', output='screen', parameters=[{'autostart': True, 'node_names': ['shield_vio_estimator', 'shield_vio_health_monitor', 'shield_vio_failure_predictor', 'shield_vio_supervisor'], 'bond_timeout': 0.0}], condition=IfCondition(protective))
    manager_unprotected = Node(package='nav2_lifecycle_manager', executable='lifecycle_manager', name='shield_vio_lifecycle_manager_unprotected', output='screen', parameters=[{'autostart': True, 'node_names': ['shield_vio_estimator', 'shield_vio_health_monitor'], 'bond_timeout': 0.0}], condition=UnlessCondition(protective))
    sim_launch = IncludeLaunchDescription(PythonLaunchDescriptionSource(sim))
    nav_include = IncludeLaunchDescription(PythonLaunchDescriptionSource(nav))
    nav_protected = GroupAction(condition=IfCondition(protective), actions=[nav_include])
    nav_unprotected = GroupAction(condition=UnlessCondition(protective), actions=[SetRemap(src='/cmd_vel_smoothed', dst='/cmd_vel'), nav_include])
    view = Node(package='rviz2', executable='rviz2', arguments=['-d', rviz_cfg], parameters=[{'use_sim_time': True}], output='screen', condition=IfCondition(rviz))
    return LaunchDescription([
        DeclareLaunchArgument('model_set_yaml', default_value='', description='Path to a frozen, calibrated multi-horizon model-set YAML; empty causes the predictor lifecycle configure step to fail closed.'),
        DeclareLaunchArgument('rviz', default_value='true'),
        DeclareLaunchArgument('protective_supervisor', default_value='true', description='Set false only for the paired unprotected Nav2 baseline.'),
        sim_launch, estimator, health, features, predictor, supervisor, manager, manager_unprotected,
        nav_protected, nav_unprotected, view,
    ])
