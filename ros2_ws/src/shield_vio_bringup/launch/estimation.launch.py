"""Start the Gazebo sensor path and activate the internal estimator and health stack."""
from launch import LaunchDescription
from launch.actions import IncludeLaunchDescription
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import PathJoinSubstitution
from launch_ros.actions import LifecycleNode, Node
from launch_ros.substitutions import FindPackageShare


def generate_launch_description():
    simulation = PathJoinSubstitution(
        [FindPackageShare("shield_vio_gazebo"), "launch", "simulation.launch.py"]
    )
    estimator_config = PathJoinSubstitution(
        [FindPackageShare("shield_vio_bringup"), "config", "estimator.yaml"]
    )
    monitor_config = PathJoinSubstitution(
        [FindPackageShare("shield_vio_health_monitor"), "config", "health_monitor.yaml"]
    )
    estimator = LifecycleNode(
        package="shield_vio_estimator",
        executable="stereo_eskf",
        name="shield_vio_estimator",
        namespace="/",
        output="screen",
        parameters=[estimator_config, {"use_sim_time": True}],
    )
    monitor = LifecycleNode(
        package="shield_vio_health_monitor",
        executable="health_liveness_node",
        name="shield_vio_health_monitor",
        namespace="/",
        output="screen",
        parameters=[monitor_config, {"use_sim_time": True}],
    )
    features = Node(
        package="shield_vio_health_monitor",
        executable="feature_vector_node.py",
        name="shield_vio_feature_vector",
        output="screen",
        parameters=[{"use_sim_time": True}],
    )
    lifecycle_manager = Node(
        package="nav2_lifecycle_manager",
        executable="lifecycle_manager",
        name="shield_vio_estimation_lifecycle_manager",
        output="screen",
        parameters=[
            {
                "autostart": True,
                "node_names": ["shield_vio_estimator", "shield_vio_health_monitor"],
                "bond_timeout": 0.0,
            }
        ],
    )
    return LaunchDescription(
        [IncludeLaunchDescription(PythonLaunchDescriptionSource(simulation)), estimator, monitor, features, lifecycle_manager]
    )
