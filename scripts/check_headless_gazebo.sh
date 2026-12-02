#!/usr/bin/env bash
# Launch the real ROS-Gazebo sensor path and require observed sensor messages.
set -euo pipefail
source /opt/ros/jazzy/setup.bash
source ros2_ws/install/setup.bash
log_file="${TMPDIR:-/tmp}/shield-vio-gazebo-headless.log"
ros2 launch shield_vio_gazebo simulation.launch.py >"$log_file" 2>&1 &
launch_pid=$!
cleanup() {
  kill "$launch_pid" 2>/dev/null || true
  wait "$launch_pid" 2>/dev/null || true
}
trap cleanup EXIT
required_topics=(/clock /imu/raw /scan /wheel/odom /stereo/left/image_raw /stereo/right/image_raw /shield_vio/degraded/imu /shield_vio/degraded/left/image_raw /shield_vio/degraded/right/image_raw)
for topic in "${required_topics[@]}"; do
  received=false
  for _ in $(seq 1 60); do
    if ! kill -0 "$launch_pid" 2>/dev/null; then
      cat "$log_file" >&2
      echo "Gazebo launch exited before publishing $topic" >&2
      exit 1
    fi
    if timeout 2 ros2 topic echo --once "$topic" >/dev/null 2>&1; then
      received=true
      break
    fi
    sleep 1
  done
  if [[ "$received" != true ]]; then
    cat "$log_file" >&2
    echo "No message received on $topic within 60 seconds" >&2
    exit 1
  fi
  echo "Observed message on $topic"
done
