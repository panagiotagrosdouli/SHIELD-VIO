from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, ExecuteProcess, TimerAction
from launch.substitutions import LaunchConfiguration, PathJoinSubstitution, Command
from launch_ros.actions import Node
from launch_ros.substitutions import FindPackageShare


def generate_launch_description():
    world = LaunchConfiguration("world")
    degradation = LaunchConfiguration("degradation_config")
    world_default = PathJoinSubstitution([FindPackageShare("shield_vio_gazebo"), "worlds", "shield_world.sdf"])
    bridge_config = PathJoinSubstitution([FindPackageShare("shield_vio_gazebo"), "config", "bridge.yaml"])
    model = PathJoinSubstitution([FindPackageShare("shield_vio_description"), "urdf", "shield_mobile.urdf.xacro"])
    xacro_command = Command(["xacro ", model])
    gazebo = ExecuteProcess(cmd=["gz", "sim", "-r", "-s", world], output="screen")
    robot_state = Node(
        package="robot_state_publisher",
        executable="robot_state_publisher",
        parameters=[{"robot_description": xacro_command, "use_sim_time": True}],
        output="screen",
    )
    bridge = Node(
        package="ros_gz_bridge",
        executable="parameter_bridge",
        arguments=["--ros-args", "-p", ["config_file:=", bridge_config]],
        output="screen",
    )
    spawn = TimerAction(
        period=3.0,
        actions=[
            Node(
                package="ros_gz_sim",
                executable="create",
                arguments=["-world", "shield_world", "-topic", "/robot_description", "-name", "shield_mobile", "-x", "0", "-y", "0", "-z", "0.03"],
                output="screen",
            )
        ],
    )
    degrade = Node(
        package="shield_vio_gazebo",
        executable="sensor_degradation",
        parameters=[degradation],
        output="screen",
    )
    return LaunchDescription(
        [
            DeclareLaunchArgument("world", default_value=world_default),
            DeclareLaunchArgument(
                "degradation_config",
                default_value=PathJoinSubstitution([FindPackageShare("shield_vio_gazebo"), "config", "degradation.yaml"]),
            ),
            gazebo,
            robot_state,
            bridge,
            spawn,
            degrade,
        ]
    )
