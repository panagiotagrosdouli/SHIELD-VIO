#!/usr/bin/env bash
# Simulator-only. Never source physical robot drivers in this process.
set -eo pipefail
# Source checkout and installed ament share use the same mission orchestration.
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
launch_root="$root/shield_vio/ros2"
if [[ "${SHIELD_VIO_INSTALLED:-0}" == 1 ]]; then launch_root="$root/launch"; fi
if [[ $# < 4 ]]; then echo "usage: $0 clean|fault|manual baseline|shield OUTPUT OPENVINS_WS [--interactive] [--stereo] [--scene=indoor] [--fault-profile=combined|camera|imu] [--obstacle=moving|parked] [--smoke]"; exit 2; fi
condition="$1"; mode="$2"; out="$(realpath -m "$3")"; ws="$4"
shift 4
interactive=false; frontend=openvins; scene=lab; fault_profile=combined; obstacle=moving; smoke=false
for arg in "$@"; do
  case "$arg" in
    --interactive) interactive=true;;
    --stereo) frontend=stereo;;
    --scene=*) scene="${arg#*=}";;
    --fault-profile=*) fault_profile="${arg#*=}";;
    --obstacle=*) obstacle="${arg#*=}";;
    --smoke) smoke=true;;
    *) echo "Unknown option: $arg"; exit 2;;
  esac
done
if [[ "$interactive" == true ]]; then
  [[ -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ]] || { echo "No graphical session"; exit 2; }
fi
if [[ "$frontend" == openvins ]]; then ws="$(realpath "$ws")"; fi
[[ "$condition" == clean || "$condition" == fault || ( "$condition" == manual && "$interactive" == true ) ]]
[[ "$mode" == baseline || "$mode" == shield ]]
# Validate optional research profiles before creating output or starting ROS.
PYTHONPATH="$root:${PYTHONPATH:-}" /usr/bin/python3 -c 'import sys; from shield_vio.ros2.simulation_profiles import validate_options; validate_options(*sys.argv[1:5], smoke=sys.argv[5]=="true", interactive=sys.argv[6]=="true")' "$scene" "$condition" "$fault_profile" "$obstacle" "$smoke" "$interactive"
[[ ! -e "$out" ]]
mkdir -p "$out"
cd "$root"
# Native launch already sourced the ROS overlay; do not reset its environment.
if [[ "${SHIELD_VIO_INSTALLED:-0}" != 1 ]]; then source /opt/ros/jazzy/setup.bash; fi
if [[ "$frontend" == openvins ]]; then source "$ws/install/setup.bash"; fi
export PYTHONPATH="$root:${PYTHONPATH:-}"
export ROS_DOMAIN_ID=83 ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST
export GZ_PARTITION="shield_live_mission_${condition}_${mode}_$$"
if [[ "$interactive" == false ]]; then export LIBGL_ALWAYS_SOFTWARE=1 EGL_PLATFORM=surfaceless; fi
export ROS_LOG_DIR="$out/ros_logs"
# A private ROS domain is not a physical safety barrier. Abort on pre-existing nodes.
ros2 daemon stop >/dev/null 2>&1 || true
if [[ -n "$(ros2 node list --no-daemon)" ]]; then echo "ROS domain not empty"; exit 1; fi
appearance_seed="${SHIELD_MISSION_SEED:-1729}"
world_builder=scripts.build_gazebo_mission_world
if [[ "$scene" == indoor ]]; then world_builder=scripts.build_gazebo_indoor_world; fi
/usr/bin/python3 -m "$world_builder" --output "$out/world.sdf" --seed "$appearance_seed"
if [[ "$scene" == indoor ]]; then
  /usr/bin/python3 -m scripts.indoor_run_manifest --output "$out" --condition "$condition" \
    --mode "$mode" --frontend "$frontend" --fault-profile "$fault_profile" \
    --obstacle "$obstacle" --seed "$appearance_seed" --smoke "$smoke" --interactive "$interactive"
fi
printf '%s\n' "$appearance_seed" > "$out/appearance_seed.txt"
if [[ "$frontend" == openvins ]]; then
  /usr/bin/python3 -m scripts.configure_live_openvins --world "$out/world.sdf" \
    --template "$ws/src/open_vins/config/euroc_mav" --output "$out/openvins"
  git -C "$ws/src/open_vins" rev-parse HEAD > "$out/openvins_revision.txt"
  git -C "$ws/src/open_vins" diff HEAD > "$out/openvins_runtime.patch"
fi
printf "%s\n" "$frontend" > "$out/frontend.txt"
/usr/bin/python3 -m scripts.configure_mission_nav2 \
  --template "$(ros2 pkg prefix nav2_bringup)/share/nav2_bringup/params/nav2_params.yaml" --output "$out/nav2.yaml"
dpkg-query -W 'ros-jazzy-rtabmap*' 'ros-jazzy-nav2*' > "$out/versions.txt"
pids=()
start() { local name="$1"; shift; setsid "$@" > "$out/$name.log" 2>&1 & pids+=("$!"); }
stop() {
  local pid="$1"
  kill -INT -- "-$pid" 2>/dev/null || true
  for _ in $(seq 1 30); do
    if ! kill -0 -- "-$pid" 2>/dev/null; then break; fi
    sleep .2
  done
  kill -TERM -- "-$pid" 2>/dev/null || true
  sleep .2
  kill -KILL -- "-$pid" 2>/dev/null || true
  wait "$pid" 2>/dev/null || true
}
cleanup() {
  if [[ -n "${recovery_controller:-}" ]]; then kill "$recovery_controller" 2>/dev/null || true; fi
  if [[ -s "${recovery_pids_file:-}" ]]; then
    while read -r pid; do [[ -n "$pid" ]] && stop "$pid"; done < "$recovery_pids_file"
  fi
  if [[ -n "${nav2:-}" ]]; then stop "$nav2"; fi
  if [[ -n "${supervisor:-}" ]]; then stop "$supervisor"; fi
  for ((i=${#pids[@]}-1;i>=0;i--)); do stop "${pids[i]}"; done
  ros2 daemon stop >/dev/null 2>&1 || true
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
odom_args=(external_odom:=/mission/odom)
if [[ "$frontend" == stereo ]]; then
  odom_args=(odom_topic:=/mission/odom odom_input_prefix:=/mission)
fi
start slam ros2 launch "$launch_root/stereo_slam.launch.py" \
  use_sim_time:=true database:="$out/map.db" navigation_grid:=true \
  approx_sync:=true sensor_qos:=1 "${odom_args[@]}" \
  left_image:=/mission/slam/left/image_rect right_image:=/mission/slam/right/image_rect \
  left_info:=/mission/slam/left/camera_info right_info:=/mission/slam/right/camera_info
slam=${pids[-1]}
if [[ "$frontend" == openvins ]]; then
  start openvins ros2 launch "$launch_root/live_openvins.launch.py" \
    config:="$out/openvins/config/estimator_config.yaml"
  openvins=${pids[-1]}
  continuity_file="$out/odom_continuity.json"
  start vio_adapter /usr/bin/python3 -m shield_vio.ros2.live_openvins_adapter \
    --output "$out/vio_adapter.json" --continuity-file "$continuity_file"
  vio_adapter=${pids[-1]}
fi
start stereo_bridge /usr/bin/python3 -m shield_vio.ros2.gazebo_stereo_bridge --world "$out/world.sdf" --imu-origin
start faults /usr/bin/python3 -m shield_vio.ros2.mission_fault_relay --condition "$condition" --output "$out/faults.csv" --scene "$scene" --fault-profile "$fault_profile" --obstacle "$obstacle"
supervisor_args=()
if [[ "$interactive" == true ]]; then supervisor_args+=(--operator-controls); fi
if [[ "${SHIELD_LIVE_ODOM_GUARD:-0}" == 1 ]]; then supervisor_args+=(--odom-divergence-guard); fi
start supervisor /usr/bin/python3 -m shield_vio.ros2.mission_supervisor --mode "$mode" --output "$out/commands.csv" "${supervisor_args[@]}"
supervisor=${pids[-1]}
start evidence /usr/bin/python3 -m shield_vio.ros2.slam_evidence --output "$out/slam" --odom-topic /mission/odom --grid-topic /map --min-nodes 3 --duration "$([[ "$interactive" == true ]] && echo 28800 || echo 1800)"
evidence=${pids[-1]}
start truth /usr/bin/python3 -m shield_vio.ros2.mission_truth --output "$out/evaluation_only/truth.csv" --obstacle-output "$out/evaluation_only/obstacle.csv"
truth=${pids[-1]}
start bridge ros2 run ros_gz_bridge parameter_bridge \
  '/clock@rosgraph_msgs/msg/Clock[gz.msgs.Clock' \
  '/shield_lab/left/image@sensor_msgs/msg/Image[gz.msgs.Image' \
  '/shield_lab/right/image@sensor_msgs/msg/Image[gz.msgs.Image' \
  '/shield_lab/left/camera_info@sensor_msgs/msg/CameraInfo[gz.msgs.CameraInfo' \
  '/shield_lab/right/camera_info@sensor_msgs/msg/CameraInfo[gz.msgs.CameraInfo' \
  '/shield_lab/imu@sensor_msgs/msg/Imu[gz.msgs.IMU' \
  '/shield_lab/scan@sensor_msgs/msg/LaserScan[gz.msgs.LaserScan' \
  '/model/shield_lab_robot/pose@tf2_msgs/msg/TFMessage[gz.msgs.Pose_V' \
  '/model/crossing_obstacle/pose@tf2_msgs/msg/TFMessage[gz.msgs.Pose_V' \
  '/shield_lab/gz_cmd_vel@geometry_msgs/msg/Twist]gz.msgs.Twist' \
  '/shield_lab/obstacle_target@std_msgs/msg/Float64]gz.msgs.Double'
# Start the manager but defer lifecycle transitions until genuine VIO/SLAM inputs exist.
start nav2 ros2 launch nav2_bringup navigation_launch.py use_sim_time:=true \
  params_file:="$out/nav2.yaml" autostart:=false use_composition:=False
nav2=${pids[-1]}
sleep 6
if [[ "$interactive" == true ]]; then
  start gazebo gz sim -v 3 -r "$out/world.sdf"
  gazebo=${pids[-1]}
  start visualization /usr/bin/python3 -m shield_vio.ros2.mission_visualization --world "$out/world.sdf"
  start rviz ros2 run rviz2 rviz2 -d "$PWD/assets/simulation/live_mission.rviz" --ros-args -p use_sim_time:=true
  start panel /usr/bin/python3 -m shield_vio.ros2.mission_panel --condition "$condition" --mode "$mode" --frontend "$frontend" --scene "$scene" --fault-profile "$fault_profile" --obstacle "$obstacle"
  start mission /usr/bin/python3 -m shield_vio.ros2.mission_nav2 --manage-startup --interactive --scene "$scene" --output "$out/mission.json"
  mission=${pids[-1]}
  # Closing either GUI or readiness process ends the interactive session.
  while true; do
    for pid in "${pids[@]}"; do
      if ! kill -0 "$pid" 2>/dev/null; then
        wait "$pid" || exit $?
        exit 0
      fi
    done
    sleep 1
  done
fi
start gazebo gz sim -v 3 -s -r --headless-rendering "$out/world.sdf"
gazebo=${pids[-1]}
status=0
mission_args=(--manage-startup --scene "$scene")
if [[ "$smoke" == true ]]; then mission_args+=(--smoke); fi
if [[ "${SHIELD_IN_MISSION_RECOVERY:-0}" == 1 ]]; then
  [[ "$frontend" == openvins && "$interactive" == false && "$smoke" == false ]] || {
    echo "in-mission recovery requires non-interactive OpenVINS without smoke mode" >&2
    exit 2
  }
  restart_at="${SHIELD_IN_MISSION_RESTART_AT:-40}"
  epoch="${SHIELD_IN_MISSION_RECOVERY_EPOCH:-1}"
  recovery_pids_file="$out/recovery_processes.txt"
  recovery_epoch_topic="${SHIELD_IN_MISSION_RECOVERY_EPOCH_TOPIC:-/mission/recovery_epoch}"
  [[ "$restart_at" =~ ^[0-9]+([.][0-9]+)?$ && "$epoch" =~ ^[0-9]+$ ]] || {
    echo "invalid in-mission recovery timing or epoch" >&2
    exit 2
  }
  : > "$recovery_pids_file"
  (
    trap - EXIT INT TERM
    sleep "$restart_at"
    stop "$openvins"
    stop "$vio_adapter"
    setsid ros2 launch "$launch_root/live_openvins.launch.py" \
      config:="$out/openvins/config/estimator_config.yaml" > "$out/recovery_openvins.log" 2>&1 &
    fresh_openvins=$!
    setsid /usr/bin/python3 -m shield_vio.ros2.live_openvins_adapter \
      --output "$out/recovery_vio_adapter.json" --continuity-file "$continuity_file" \
      > "$out/recovery_vio_adapter.log" 2>&1 &
    fresh_adapter=$!
    printf '%s\n%s\n' "$fresh_openvins" "$fresh_adapter" > "$recovery_pids_file"
    printf '{"epoch":%s,"restart_at_s":%s,"old_openvins_pid":%s,"old_adapter_pid":%s,"fresh_openvins_pid":%s,"fresh_adapter_pid":%s}\n' \
      "$epoch" "$restart_at" "$openvins" "$vio_adapter" "$fresh_openvins" "$fresh_adapter" > "$out/recovery_receipt.json"
    ros2 topic pub --once "$recovery_epoch_topic" std_msgs/msg/UInt64 "{data: $epoch}" > "$out/recovery_epoch.log" 2>&1
  ) &
  recovery_controller=$!
  mission_args+=(--allow-recovery --recovery-epoch-topic "$recovery_epoch_topic")
fi
/usr/bin/python3 -m shield_vio.ros2.mission_nav2 "${mission_args[@]}" --output "$out/mission.json" 2>&1 | tee "$out/mission.log" || status=$?
stop "$nav2"
stop "$supervisor"
stop "$evidence"
stop "$truth"
stop "$slam"
stop "$gazebo"
test -s "$out/map.db"
/usr/bin/python3 -c 'import sqlite3,sys; c=sqlite3.connect(sys.argv[1]); assert c.execute("PRAGMA integrity_check").fetchone()==("ok",)' "$out/map.db"
exit "$status"

