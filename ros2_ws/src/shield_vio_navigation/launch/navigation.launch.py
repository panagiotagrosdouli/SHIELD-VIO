from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration, PathJoinSubstitution
from launch_ros.substitutions import FindPackageShare


def generate_launch_description():
    params = LaunchConfiguration('params_file')
    map_file = LaunchConfiguration('map')
    localization = PathJoinSubstitution([FindPackageShare('nav2_bringup'), 'launch', 'localization_launch.py'])
    nav2 = PathJoinSubstitution([FindPackageShare('nav2_bringup'), 'launch', 'navigation_launch.py'])
    return LaunchDescription([
        DeclareLaunchArgument('params_file', default_value=PathJoinSubstitution([FindPackageShare('shield_vio_navigation'), 'config', 'nav2.yaml'])),
        DeclareLaunchArgument('map', default_value=PathJoinSubstitution([FindPackageShare('shield_vio_navigation'), 'maps', 'shield_world.yaml'])),
        IncludeLaunchDescription(PythonLaunchDescriptionSource(localization), launch_arguments={'map': map_file, 'params_file': params, 'use_sim_time': 'true', 'autostart': 'true'}.items()),
        IncludeLaunchDescription(PythonLaunchDescriptionSource(nav2), launch_arguments={'params_file': params, 'use_sim_time': 'true', 'autostart': 'true'}.items()),
    ])
