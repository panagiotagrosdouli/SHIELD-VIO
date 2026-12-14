#!/usr/bin/env bash
# Simulator-only. Never source physical robot drivers in this process.
set -eo pipefail
if [[ $# != 4 ]]; then echo "usage: $0 clean|fault baseline|shield OUTPUT OPENVINS_WS"; exit 2; fi
condition="$1"; mode="$2"; out="$(realpath -m "$3")"; ws="$(realpath "$4")"
[[ "$condition" == clean || "$condition" == fault ]]
[[ "$mode" == baseline || "$mode" == shield ]]
[[ ! -e "$out" ]]
mkdir -p "$out"
source /opt/ros/jazzy/setup.bash
source "$ws/install/setup.bash"
export PYTHONPATH="$PWD:$PYTHONPATH"
export ROS_DOMAIN_ID=83 ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST
export GZ_PARTITION="shield_live_mission_${condition}_${mode}_$$"
export LIBGL_ALWAYS_SOFTWARE=1 EGL_PLATFORM=surfaceless
export ROS_LOG_DIR="$out/ros_logs"
# A private ROS domain is not a physical safety barrier. Abort on pre-existing nodes.
ros2 daemon stop >/dev/null 2>&1 || true
if [[ -n "$(ros2 node list --no-daemon)" ]]; then echo "ROS domain not empty"; exit 1; fi
/usr/bin/python3 -m scripts.build_gazebo_mission_world --output "$out/world.sdf"
/usr/bin/python3 -m scripts.configure_live_openvins --world "$out/world.sdf" \
  --template "$ws/src/open_vins/config/euroc_mav" --output "$out/openvins"
/usr/bin/python3 -m scripts.configure_mission_nav2 \
  --template "$(ros2 pkg prefix nav2_bringup)/share/nav2_bringup/params/nav2_params.yaml" --output "$out/nav2.yaml"
git -C "$ws/src/open_vins" rev-parse HEAD > "$out/openvins_revision.txt"
dpkg-query -W 'ros-jazzy-rtabmap*' 'ros-jazzy-nav2*' > "$out/versions.txt"
pids=()
start() { local name="$1"; shift; "$@" > "$out/$name.log" 2>&1 & pids+=("$!"); }
stop() {
  local pid="$1"
  kill -INT "$pid" 2>/dev/null || true
  for _ in $(seq 1 30); do
    if ! kill -0 "$pid" 2>/dev/null; then break; fi
    sleep .2
  done
  kill -TERM "$pid" 2>/dev/null || true
  wait "$pid" 2>/dev/null || true
}
cleanup() {
  for ((i=${#pids[@]}-1;i>=0;i--)); do stop "${pids[i]}"; done
  ros2 daemon stop >/dev/null 2>&1 || true
}
trap cleanup EXIT
start slam ros2 launch "$PWD/shield_vio/ros2/stereo_slam.launch.py" \
  use_sim_time:=true database:="$out/map.db" navigation_grid:=true \
  approx_sync:=true external_odom:=/mission/odom \
  left_image:=/mission/slam/left/image_rect right_image:=/mission/slam/right/image_rect \
  left_info:=/mission/slam/left/camera_info right_info:=/mission/slam/right/camera_info
slam=${pids[-1]}
start openvins ros2 launch "$PWD/shield_vio/ros2/live_openvins.launch.py" \
  config:="$out/openvins/config/estimator_config.yaml"
start vio_adapter /usr/bin/python3 -m shield_vio.ros2.live_openvins_adapter
start stereo_bridge /usr/bin/python3 -m shield_vio.ros2.gazebo_stereo_bridge --world "$out/world.sdf" --imu-origin
start faults /usr/bin/python3 -m shield_vio.ros2.mission_fault_relay --condition "$condition" --output "$out/faults.csv"
start supervisor /usr/bin/python3 -m shield_vio.ros2.mission_supervisor --mode "$mode" --output "$out/commands.csv"
supervisor=${pids[-1]}
start evidence /usr/bin/python3 -m shield_vio.ros2.slam_evidence --output "$out/slam" --odom-topic /mission/odom --grid-topic /map --min-nodes 3 --duration 1800
evidence=${pids[-1]}
start truth /usr/bin/python3 -m shield_vio.ros2.mission_truth --output "$out/evaluation_only/truth.csv"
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
  '/shield_lab/gz_cmd_vel@geometry_msgs/msg/Twist]gz.msgs.Twist' \
  '/shield_lab/obstacle_target@std_msgs/msg/Float64]gz.msgs.Double'
start nav2 ros2 launch nav2_bringup navigation_launch.py use_sim_time:=true \
  params_file:="$out/nav2.yaml" autostart:=true use_composition:=False
nav2=${pids[-1]}
sleep 6
start gazebo gz sim -v 3 -s -r --headless-rendering "$out/world.sdf"
gazebo=${pids[-1]}
status=0
/usr/bin/python3 -m shield_vio.ros2.mission_nav2 --output "$out/mission.json" 2>&1 | tee "$out/mission.log" || status=$?
stop "$nav2"
stop "$supervisor"
stop "$evidence"
stop "$truth"
stop "$slam"
stop "$gazebo"
test -s "$out/map.db"
/usr/bin/python3 -c 'import sqlite3,sys; c=sqlite3.connect(sys.argv[1]); assert c.execute("PRAGMA integrity_check").fetchone()==("ok",)' "$out/map.db"
exit "$status"
