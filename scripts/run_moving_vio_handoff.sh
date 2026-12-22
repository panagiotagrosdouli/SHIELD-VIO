#!/usr/bin/env bash
# Simulator-only bounded motion; optional read-only live Nav2 planning after stop.
set -eo pipefail
[[ $# == 3 || $# == 4 || $# == 5 ]] || { echo "usage: $0 SOURCE_CLEAN_ARM OUTPUT OPENVINS_WS [original|strict_disparity|bootstrap_only] [--replan|--relocalize]"; exit 2; }
zupt_profile=${4:-original}
[[ "$zupt_profile" == original || "$zupt_profile" == strict_disparity || "$zupt_profile" == bootstrap_only ]]
replan="${5:-}"
[[ -z "$replan" || "$replan" == --replan || "$replan" == --relocalize ]]
map_duration=160; fresh_duration=90
if [[ "$replan" == --replan ]]; then map_duration=340; fresh_duration=280; fi
if [[ "$replan" == --relocalize ]]; then map_duration=250; fresh_duration=180; fi
scenario=near
ws="$(realpath "$3")"
src="$(realpath "$1")"
out="$(realpath -m "$2")"
test ! -e "$out"
mkdir -p "$out"
source /opt/ros/jazzy/setup.bash
source "$ws/install/setup.bash"
export ROS_DOMAIN_ID=90 SHIELD_SIM_HANDOFF=1 ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST
export GZ_PARTITION="shield_moving_handoff_$$" LIBGL_ALWAYS_SOFTWARE=1 EGL_PLATFORM=surfaceless
export ROS_LOG_DIR="$out/ros_logs" PYTHONPATH="$PWD:${PYTHONPATH:-}"
ros2 daemon stop >/dev/null 2>&1 || true
[[ -z "$(ros2 node list --no-daemon)" ]]
# Only the simulator gets the displaced spawn. The localization node receives
# neither a start-pose topic nor Gazebo truth, and works on its own database copy.
python3 - "$src" "$out" "$scenario" <<'PY'
import hashlib,json,sqlite3,sys,shutil,xml.etree.ElementTree as ET
from pathlib import Path
src,out=map(Path,sys.argv[1:3])
scenario=sys.argv[3]
spawn={"near":(.65,0.,0.),"far":(1.1,0.,0.),"turned":(.8,.35,1.5707963267948966)}[scenario]
assert json.loads((src/"mission.json").read_text())["mission_complete"]
assert (src/"appearance_seed.txt").read_text().strip()=="1729"
with sqlite3.connect(f"file:{src/'map.db'}?mode=ro",uri=True) as db:
    assert db.execute("PRAGMA integrity_check").fetchone()==("ok",)
shutil.copy2(src/"map.db",out/"localization.db")
tree=ET.parse(src/"world.sdf")
pose=tree.getroot().find("world/model[@name='shield_lab_robot']/pose")
v=pose.text.split()
assert len(v)==6
v[0],v[1],v[5]=map(str,spawn)
pose.text=" ".join(v)
tree.write(out/"world.sdf",encoding="utf-8",xml_declaration=True)
receipt={"source_map_sha256":hashlib.sha256((src/"map.db").read_bytes()).hexdigest(),
         "source_world_sha256":hashlib.sha256((src/"world.sdf").read_bytes()).hexdigest(),
         "scenario":scenario,"spawn_x_m":spawn[0],"spawn_y_m":spawn[1],"spawn_yaw_rad":spawn[2],"spawn_provided_to_estimator":False,
         "frontend":"independent_rtabmap_stereo","motion_authorized":False,"bounded_simulation_motion_protocol":True}
(out/"receipt.json").write_text(json.dumps(receipt,indent=2)+"\n")
PY
/usr/bin/python3 -m scripts.configure_live_openvins --world "$out/world.sdf" \
  --template "$ws/src/open_vins/config/euroc_mav" --output "$out/openvins"
/usr/bin/python3 -m scripts.configure_moving_zupt --config "$out/openvins/config/estimator_config.yaml" --profile "$zupt_profile"
git -C "$ws/src/open_vins" rev-parse HEAD > "$out/openvins_revision.txt"
git -C "$ws/src/open_vins" diff HEAD > "$out/openvins_runtime.patch"
pids=()
start() { local name="$1"; shift; setsid "$@" > "$out/$name.log" 2>&1 & pids+=("$!"); }
cleanup() {
  for ((i=${#pids[@]}-1;i>=0;i--)); do
    kill -INT -- "-${pids[i]}" 2>/dev/null || true
  done
  sleep 3
  for pid in "${pids[@]}"; do
    kill -TERM -- "-$pid" 2>/dev/null || true
  done
  sleep 2
  for pid in "${pids[@]}"; do
    kill -KILL -- "-$pid" 2>/dev/null || true
    wait "$pid" 2>/dev/null || true
  done
  ros2 daemon stop >/dev/null 2>&1 || true
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
start slam ros2 launch "$PWD/shield_vio/ros2/stereo_slam.launch.py" mode:=localization \
  database:="$out/localization.db" use_sim_time:=true navigation_grid:=true \
  approx_sync:=true sensor_qos:=1
slam_pid=${pids[-1]}
start stereo /usr/bin/python3 -m shield_vio.ros2.gazebo_stereo_bridge --world "$out/world.sdf" --imu-origin
start relay /usr/bin/python3 -m shield_vio.ros2.mission_fault_relay --condition clean --output "$out/relay.csv"
start truth /usr/bin/python3 -m shield_vio.ros2.mission_truth --output "$out/evaluation_only/truth.csv"
start bridge ros2 run ros_gz_bridge parameter_bridge \
  '/clock@rosgraph_msgs/msg/Clock[gz.msgs.Clock' \
  '/shield_lab/left/image@sensor_msgs/msg/Image[gz.msgs.Image' \
  '/shield_lab/right/image@sensor_msgs/msg/Image[gz.msgs.Image' \
  '/shield_lab/left/camera_info@sensor_msgs/msg/CameraInfo[gz.msgs.CameraInfo' \
  '/shield_lab/right/camera_info@sensor_msgs/msg/CameraInfo[gz.msgs.CameraInfo' \
  '/shield_lab/imu@sensor_msgs/msg/Imu[gz.msgs.IMU' \
  '/shield_lab/scan@sensor_msgs/msg/LaserScan[gz.msgs.LaserScan' \
  '/model/shield_lab_robot/pose@tf2_msgs/msg/TFMessage[gz.msgs.Pose_V' \
  '/shield_lab/gz_cmd_vel@geometry_msgs/msg/Twist]gz.msgs.Twist'
start stereo_odom_evidence /usr/bin/python3 -m shield_vio.ros2.stereo_odom_evidence --output "$out/stereo_odom.csv" --duration "$map_duration"
stereo_evidence_pid=${pids[-1]}
start map_evidence /usr/bin/python3 -m shield_vio.ros2.relocalization_evidence --output "$out" --duration "$map_duration"
map_evidence_pid=${pids[-1]}
start gazebo gz sim -v 3 -s -r --headless-rendering "$out/world.sdf"

# The raw OpenVINS stream has its own global frame and no TF authority here.
start prior_openvins ros2 launch "$PWD/shield_vio/ros2/live_openvins.launch.py" \
  config:="$out/openvins/config/estimator_config.yaml"
prior_pid=${pids[-1]}
/usr/bin/python3 -m shield_vio.ros2.vio_epoch_evidence --output "$out/prior_vio.csv" --duration 30

# Terminate the entire original process group; ensure no live old process can
# publish into the new epoch. An intentional signal-exit is not mission success.
kill -INT -- "-$prior_pid" 2>/dev/null || true
sleep 4
kill -TERM -- "-$prior_pid" 2>/dev/null || true
sleep 2
kill -KILL -- "-$prior_pid" 2>/dev/null || true
wait "$prior_pid" 2>/dev/null || true
for _ in $(seq 1 10); do
  if ! ps -eo pgid=,stat= | awk -v g="$prior_pid" '$1==g && $2 !~ /^Z/ {found=1} END{exit !found}'; then break; fi
  sleep .2
done
if ps -eo pgid=,stat= | awk -v g="$prior_pid" '$1==g && $2 !~ /^Z/ {found=1} END{exit !found}'; then
  echo "Old OpenVINS process group still alive"; exit 1
fi
# Flush discovery and confirm no copy of the named OpenVINS node remains.
for _ in $(seq 1 20); do
  if ! ros2 node list --no-daemon | grep -Fxq /ov_msckf/run_subscribe_msckf; then break; fi
  sleep .5
done
if ros2 node list --no-daemon | grep -Fxq /ov_msckf/run_subscribe_msckf; then exit 1; fi
fresh_env=0
motion_args=()
if [[ -n "$replan" ]]; then motion_args+=(--verify-live-stop); fi
if [[ "$zupt_profile" == bootstrap_only ]]; then
  fresh_env=1
  motion_args+=(--require-bootstrap-cutoff)
fi
start fresh_openvins env SHIELD_ZUPT_BOOTSTRAP_ONLY="$fresh_env" ros2 launch "$PWD/shield_vio/ros2/live_openvins.launch.py" \
  config:="$out/openvins/config/fresh_estimator_config.yaml"
fresh_pid=${pids[-1]}
printf '{"prior_pid":%s,"fresh_pid":%s,"prior_group_stopped":true,"motion_authorized":false}\n' \
  "$prior_pid" "$fresh_pid" > "$out/epoch_processes.json"
start fresh_evidence /usr/bin/python3 -m shield_vio.ros2.vio_epoch_evidence --output "$out/fresh_vio.csv" --duration "$fresh_duration"
fresh_evidence_pid=${pids[-1]}
/usr/bin/python3 -m shield_vio.ros2.sim_handoff_motion --graph "$src/slam/optimized_graph.csv" --trial "$out" "${motion_args[@]}"
planner_status=0
if [[ "$replan" == --replan ]]; then
  if python3 -c 'import json,sys; sys.exit(not (json.load(open(sys.argv[1]))["status"]=="completed" and json.load(open(sys.argv[2]))["confirmed"] is True))' "$out/motion_receipt.json" "$out/live_stop_report.json"; then
    /usr/bin/python3 -m scripts.configure_probe_planner --template "$src/nav2.yaml" --output "$out/planner.yaml"
    start planner ros2 run nav2_planner planner_server --ros-args --params-file "$out/planner.yaml"
    SHIELD_TF_PROBE=1 /usr/bin/python3 -m shield_vio.ros2.runtime_tf_planner_probe --graph "$src/slam/optimized_graph.csv" --trial "$out" --after-motion || planner_status=$?
  else
    planner_status=1
  fi
fi
if [[ "$replan" == --relocalize ]]; then
  # The motion process has exited; no new actuator publisher is started.
  # Freeze original map/stereo evidence before restarting the SLAM group.
  python3 -c 'import json,sys; m=json.load(open(sys.argv[1])); s=json.load(open(sys.argv[2])); assert s["confirmed"] is True and s["stop_ns"]==m["stop_ns"] and s["motion_authorized"] is False' "$out/motion_receipt.json" "$out/live_stop_report.json"
  stop_group() {
    local pid="$1"
    kill -INT -- "-$pid" 2>/dev/null || true
    sleep 2
    kill -TERM -- "-$pid" 2>/dev/null || true
    sleep 1
    kill -KILL -- "-$pid" 2>/dev/null || true
    wait "$pid" 2>/dev/null || true
    if ps -eo pgid=,stat= | awk -v g="$pid" '$1==g && $2 !~ /^Z/ {found=1} END{exit !found}'; then
      echo "Old process group still alive: $pid"; return 1
    fi
  }
  stop_group "$map_evidence_pid"
  stop_group "$stereo_evidence_pid"
  stop_group "$slam_pid"
  for _ in $(seq 1 20); do
    if ! ros2 node list --no-daemon | grep -Eq '^/shield_slam/(rtabmap|stereo_odometry)$'; then break; fi
    sleep .5
  done
  if ros2 node list --no-daemon | grep -Eq '^/shield_slam/(rtabmap|stereo_odometry)$'; then exit 1; fi
  mkdir "$out/reacquired"
  cp "$src/map.db" "$out/reacquired/localization.db"
  map_sha="$(sha256sum "$src/map.db" | cut -d' ' -f1)"
  test "$(sha256sum "$out/reacquired/localization.db" | cut -d' ' -f1)" = "$map_sha"
  # A separate observer captures only the new epoch, never the original pose stream.
  start new_map_evidence /usr/bin/python3 -m shield_vio.ros2.relocalization_evidence --output "$out/reacquired" --duration 70
  new_evidence_pid=${pids[-1]}
  start new_slam ros2 launch "$PWD/shield_vio/ros2/stereo_slam.launch.py" mode:=localization \
    database:="$out/reacquired/localization.db" use_sim_time:=true navigation_grid:=true \
    approx_sync:=true sensor_qos:=1
  new_slam_pid=${pids[-1]}
  printf '{"prior_pid":%s,"fresh_pid":%s,"prior_group_stopped":true,"motion_authorized":false,"fresh_source_copy":true,"source_map_sha256":"%s"}\n' \
    "$slam_pid" "$new_slam_pid" "$map_sha" > "$out/reacquired/process_receipt.json"
  wait "$new_evidence_pid"
  if [[ -n "${SHIELD_NATIVE_TF_PROBE:-}" ]]; then
    test -x "$SHIELD_NATIVE_TF_PROBE"
    "$SHIELD_NATIVE_TF_PROBE" > "$out/reacquired/tf_ownership.json"
  fi
fi
wait "$fresh_evidence_pid"
if [[ "$replan" != --relocalize ]]; then wait "$map_evidence_pid"; fi
cleanup
trap - EXIT
python3 - "$src" "$out" <<'PY'
import hashlib,json,sys
from pathlib import Path
src,out=map(Path,sys.argv[1:])
assert hashlib.sha256((src/"map.db").read_bytes()).hexdigest()==json.loads((out/"receipt.json").read_text())["source_map_sha256"]
PY
moving_status=0
/usr/bin/python3 -m scripts.evaluate_moving_vio_handoff --source "$src" --trial "$out" || moving_status=$?

if [[ "$replan" == --relocalize ]]; then
  /usr/bin/python3 -m scripts.evaluate_stationary_map_reacquisition --source "$src" --trial "$out"
  # The reacquisition diagnostic is independent of the original motion verdict.
  exit 0
fi
if [[ "$replan" == --replan ]]; then
  /usr/bin/python3 -m scripts.evaluate_post_motion_replan --trial "$out" --require-live-stop
  exit "$((moving_status || planner_status))"
fi
exit "$moving_status"

