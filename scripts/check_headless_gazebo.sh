#!/usr/bin/env bash
# Launch the real ROS-Gazebo sensor path and require observed sensor messages.
set -euo pipefail
# ROS setup scripts read unset trace variables, so source them with nounset disabled.
evidence_dir="${SHIELD_VIO_EVIDENCE_DIR:-${TMPDIR:-/tmp}/shield-vio-ros-evidence}"
mkdir -p "$evidence_dir"
set +u
source /opt/ros/jazzy/setup.bash
source install/setup.bash
set -u
log_file="$evidence_dir/gazebo-estimator-launch.log"
ros2 launch shield_vio_bringup estimation.launch.py >"$log_file" 2>&1 &
launch_pid=$!
cleanup() {
  kill -INT "$launch_pid" 2>/dev/null || true
  wait "$launch_pid" 2>/dev/null || true
}
trap cleanup EXIT
for _ in $(seq 1 90); do
  if ! kill -0 "$launch_pid" 2>/dev/null; then
    cat "$log_file" >&2
    echo "Gazebo/estimator launch exited before the runtime audit" >&2
    exit 1
  fi
  if timeout 2 ros2 lifecycle get /shield_vio_estimator 2>/dev/null | grep -q active; then
    break
  fi
  sleep 1
done
timeout 60 ros2 run shield_vio_benchmark check_estimator_runtime --timeout-s 45
# Preserve the effective estimator parameters alongside the timestamped audit.
ros2 param dump /shield_vio_estimator >"$evidence_dir/estimator-parameters.yaml"
cp ros2_ws/src/shield_vio_gazebo/config/degradation.yaml "$evidence_dir/degradation-profile.yaml"
