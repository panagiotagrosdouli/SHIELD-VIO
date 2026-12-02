#!/usr/bin/env bash
set -euo pipefail
source /opt/ros/jazzy/setup.bash
if [[ -f /workspace/shield-vio/ros2_ws/install/setup.bash ]]; then
  source /workspace/shield-vio/ros2_ws/install/setup.bash
fi
exec "$@"
