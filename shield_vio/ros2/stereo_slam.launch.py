"""Read-only stereo SLAM bringup for ROS 2 Jazzy (no motion commands)."""
from pathlib import Path

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, OpaqueFunction
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def setup(context):
    def value(name):
        return LaunchConfiguration(name).perform(context)

    def flag(name):
        v = value(name).lower()
        if v not in ("true", "false"):
            raise ValueError(f"{name} must be true or false")
        return v == "true"

    database = Path(value("database")).expanduser().resolve()
    mode = value("mode")
    if mode not in ("mapping", "localization"):
        raise ValueError("mode must be mapping or localization")
    if mode == "mapping" and database.exists():
        raise FileExistsError(f"Refusing to overwrite or mix sessions: {database}")
    if mode == "localization" and not database.is_file():
        raise FileNotFoundError(database)
    database.parent.mkdir(parents=True, exist_ok=True)
    external = value("external_odom")
    approx = flag("approx_sync")
    qos = int(value("sensor_qos"))
    if qos not in (1, 2):
        raise ValueError("sensor_qos must be 1 (reliable) or 2 (best effort)")
    remaps = [
        ("left/image_rect", value("left_image")),
        ("right/image_rect", value("right_image")),
        ("left/camera_info", value("left_info")),
        ("right/camera_info", value("right_info")),
        ("odom", external or value("odom_topic")),
        ("scan", value("scan_topic")),
        ("map", "/map" if flag("navigation_grid") else "/shield_slam/map"),
    ]
    common = {
        "frame_id": value("base_frame"),
        "use_sim_time": flag("use_sim_time"),
        "approx_sync": approx,
        "approx_sync_max_interval": 0.015,
        "topic_queue_size": 30,
        "sync_queue_size": 60,
        "qos_camera_info": qos,
        "wait_for_transform": 0.2,
    }
    nodes = []
    if not external:
        odom_remaps = remaps.copy()
        prefix = value("odom_input_prefix").rstrip("/")
        if prefix:
            odom_remaps = [(k, prefix + "/" + k) if k in (
                "left/image_rect", "right/image_rect", "left/camera_info", "right/camera_info"
            ) else (k, v) for k, v in remaps]
        nodes.append(Node(
            package="rtabmap_odom", executable="stereo_odometry",
            namespace="shield_slam", name="stereo_odometry", output="screen",
            parameters=[common, {
                "odom_frame_id": value("odom_frame"), "qos": qos,
                "publish_tf": True,
                "wait_imu_to_init": False,
            }], remappings=odom_remaps,
        ))
    navigation = flag("navigation_grid")
    if navigation:
        # Raw stereo callbacks do not synchronize a LaserScan in RTAB-Map.
        # Pack stereo without converting it to a depth image; RGBDImage supports both.
        nodes.append(Node(package="rtabmap_sync", executable="stereo_sync",
                          namespace="shield_slam", output="screen",
                          parameters=[common, {"qos": qos, "approx_sync": False}],
                          remappings=remaps))
    nodes.append(Node(
        package="rtabmap_slam", executable="rtabmap",
        namespace="shield_slam", name="rtabmap", output="screen",
        parameters=[common, {
            "subscribe_stereo": not navigation, "subscribe_rgbd": navigation,
            "rgbd_cameras": 1, "subscribe_depth": False,
            "subscribe_rgb": False, "subscribe_odom_info": False,
            "subscribe_odom": True, "odom_frame_id": "",
            "map_frame_id": value("map_frame"), "publish_tf": True,
            "database_path": str(database), "qos_odom": qos, "qos_image": qos,
            "Rtabmap/ImagesAlreadyRectified": "true",
            "Mem/IncrementalMemory": "true" if mode == "mapping" else "false",
            "Mem/InitWMWithAllNodes": "false" if mode == "mapping" else "true",
            "Reg/Strategy": "0",
            "RGBD/OptimizeFromGraphEnd": "false",
            "subscribe_scan": flag("navigation_grid"), "qos_scan": qos,
            # Exact camera pairing is preserved; scan/odom fusion tolerates 10 Hz lidar phase.
            "approx_sync_max_interval": 0.06 if navigation else 0.015,
            "Grid/Sensor": "0" if flag("navigation_grid") else "1",
            "Grid/3D": "false" if flag("navigation_grid") else "true",
            "Grid/RayTracing": "true" if flag("navigation_grid") else "false",
            "Reg/Force3DoF": "true" if flag("navigation_grid") else "false",
            "RGBD/LinearUpdate": "0.10", "RGBD/AngularUpdate": "0.10",
        }], remappings=remaps,
    ))
    if flag("viz"):
        nodes.append(Node(package="rviz2", executable="rviz2", output="screen",
                          parameters=[{"use_sim_time": flag("use_sim_time")}]))
    return nodes


def generate_launch_description():
    defaults = {
        "database": "~/.ros/shield_slam.db", "mode": "mapping",
        "left_image": "/stereo/left/image_rect", "right_image": "/stereo/right/image_rect",
        "left_info": "/stereo/left/camera_info", "right_info": "/stereo/right/camera_info",
        "base_frame": "base_link", "odom_frame": "odom", "map_frame": "map",
        "external_odom": "", "odom_topic": "/shield_slam/odom",
        "odom_input_prefix": "", "approx_sync": "false", "sensor_qos": "2",
        "use_sim_time": "false", "viz": "false",
        "navigation_grid": "false", "scan_topic": "/mission/scan",
    }
    return LaunchDescription([
        *[DeclareLaunchArgument(k, default_value=v) for k, v in defaults.items()],
        OpaqueFunction(function=setup),
    ])
