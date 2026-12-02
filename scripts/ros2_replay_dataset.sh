#!/usr/bin/env bash
# Replay a rosbag2 recording after launching shield_vio_bringup replay.launch.py.
set -euo pipefail
if [[ $# -lt 1 ]]; then echo "Usage: $0 BAG_DIRECTORY [ros2 bag play options...]" >&2; exit 2; fi
bag="$1"; shift
if [[ ! -d "$bag" ]]; then echo "Bag directory does not exist: $bag" >&2; exit 2; fi
if ! command -v ros2 >/dev/null 2>&1; then echo "ROS 2 is not sourced; source /opt/ros/jazzy/setup.bash and ros2_ws/install/setup.bash" >&2; exit 2; fi
exec ros2 bag play "$bag" --clock "$@"
