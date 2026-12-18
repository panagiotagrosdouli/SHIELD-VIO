"""Installed ROS 2 entry point for the simulator-only SHIELD-VIO mission."""
from datetime import datetime, timezone
from pathlib import Path
import uuid

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, ExecuteProcess, OpaqueFunction
from launch.substitutions import LaunchConfiguration

from shield_vio.ros2.simulation_profiles import validate_options


def setup(context):
    def val(name):
        return LaunchConfiguration(name).perform(context)

    gui = val("gui").lower()
    frontend, mode, condition = val("frontend"), val("mode"), val("condition")
    if gui not in ("true", "false") or frontend not in ("stereo", "openvins"):
        raise ValueError("gui must be true/false; frontend must be stereo/openvins")
    if mode not in ("shield", "baseline") or condition not in ("manual", "clean", "fault"):
        raise ValueError("invalid mode or condition")
    if condition == "manual" and gui == "false":
        raise ValueError("manual requires gui:=true; use clean or fault headless")
    scene, profile, obstacle = val("scene"), val("fault_profile"), val("obstacle")
    smoke = val("smoke").lower()
    if smoke not in ("true", "false"):
        raise ValueError("smoke must be true/false")
    validate_options(scene, condition, profile, obstacle, smoke == "true", gui == "true")
    root = Path(get_package_share_directory("shield_vio"))
    output = Path(val("output")).expanduser().resolve()
    ws = Path(val("openvins_ws")).expanduser().resolve()
    if frontend == "openvins" and not (ws / "install/setup.bash").is_file():
        raise FileNotFoundError("source-built OpenVINS workspace required")
    cmd = ["bash", str(root / "scripts/run_live_vio_mission.sh"), condition,
           mode, str(output), str(ws) if frontend == "openvins" else "-"]
    cmd.extend([f"--scene={scene}", f"--fault-profile={profile}", f"--obstacle={obstacle}"])
    if smoke == "true":
        cmd.append("--smoke")
    if gui == "true":
        cmd.append("--interactive")
    if frontend == "stereo":
        cmd.append("--stereo")
    # Keep one shared orchestrator for native launch, legacy scripts and experiments.
    return [ExecuteProcess(cmd=cmd, cwd=str(root), output="screen",
                           additional_env={"SHIELD_VIO_INSTALLED": "1"},
                           sigterm_timeout="30", sigkill_timeout="15")]


def generate_launch_description():
    name = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:8]
    defaults = {"gui": "true", "frontend": "stereo", "mode": "shield",
                "condition": "manual", "scene": "lab", "fault_profile": "combined",
                "obstacle": "moving", "smoke": "false", "output": str(Path.home() / "shield_vio_runs" / name),
                "openvins_ws": str(Path.home() / "shield_openvins_ws")}
    return LaunchDescription([
        *[DeclareLaunchArgument(k, default_value=v) for k, v in defaults.items()],
        OpaqueFunction(function=setup),
    ])

