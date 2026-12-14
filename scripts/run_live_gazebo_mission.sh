#!/usr/bin/env bash
# Simulator-only. Never remap these topics to hardware.
set -eo pipefail
case "${1:-}" in
  clean_shield) domain=81 ;;
  blackout_bypass) domain=82 ;;
  blackout_shield) domain=83 ;;
  *) echo "Usage: $0 clean_shield|blackout_bypass|blackout_shield [output root]"; exit 2 ;;
esac
condition="$1"
out="${2:-live_results}/$condition"
mkdir -p "$out"
source /opt/ros/jazzy/setup.bash
export PYTHONPATH="$PWD:$PYTHONPATH"
export ROS_DOMAIN_ID="$domain" ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST
export GZ_PARTITION="shield_live_${domain}" LIBGL_ALWAYS_SOFTWARE=1 EGL_PLATFORM=surfaceless
/usr/bin/python3 -m scripts.build_gazebo_textured_world --output "$out/world.sdf"
if [[ "${SHIELD_GUI:-0}" == 1 ]]; then
  gz sim -v 3 -r "$out/world.sdf" > "$out/gazebo.log" 2>&1 &
else
  DISPLAY= gz sim -v 3 -s -r --headless-rendering "$out/world.sdf" > "$out/gazebo.log" 2>&1 &
fi
gzpid=$!
ros2 run ros_gz_bridge parameter_bridge \
  '/shield_lab/left/image@sensor_msgs/msg/Image[gz.msgs.Image' \
  '/shield_lab/right/image@sensor_msgs/msg/Image[gz.msgs.Image' \
  '/shield_lab/imu@sensor_msgs/msg/Imu[gz.msgs.IMU' \
  '/model/shield_lab_robot/pose@tf2_msgs/msg/TFMessage[gz.msgs.Pose_V' \
  '/shield_lab/odom@nav_msgs/msg/Odometry[gz.msgs.Odometry' \
  '/shield_lab/gz_cmd_vel@geometry_msgs/msg/Twist]gz.msgs.Twist' > "$out/bridge.log" 2>&1 &
bridgepid=$!
/usr/bin/python3 -m shield_vio.ros2.robot_gate_node > "$out/gate.log" 2>&1 &
gatepid=$!
trap 'kill "$gzpid" "$bridgepid" "$gatepid" 2>/dev/null || true; wait "$gzpid" "$bridgepid" "$gatepid" 2>/dev/null || true' EXIT
/usr/bin/python3 -m scripts.ros2_live_gazebo_mission --case "$condition" --output "$out" 2>&1 | tee "$out/mission.log"
