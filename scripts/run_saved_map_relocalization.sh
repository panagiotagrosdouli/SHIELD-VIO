#!/usr/bin/env bash
# Simulator-only, independent stereo relocalization; never bridge actuator commands.
set -eo pipefail
[[ $# == 2 || $# == 3 ]] || { echo "usage: $0 SOURCE_CLEAN_ARM OUTPUT [near|far|turned]"; exit 2; }
scenario="${3:-near}"
case "$scenario" in near|far|turned) ;; *) echo "Unknown scenario: $scenario"; exit 2;; esac
src="$(realpath "$1")"
out="$(realpath -m "$2")"
test ! -e "$out"
mkdir -p "$out"
source /opt/ros/jazzy/setup.bash
export ROS_DOMAIN_ID=88 ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST
export GZ_PARTITION="shield_relocalization_$$" LIBGL_ALWAYS_SOFTWARE=1 EGL_PLATFORM=surfaceless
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
         "frontend":"independent_rtabmap_stereo","motion_authorized":False}
(out/"receipt.json").write_text(json.dumps(receipt,indent=2)+"\n")
PY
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
start stereo /usr/bin/python3 -m shield_vio.ros2.gazebo_stereo_bridge --world "$out/world.sdf" --imu-origin
start relay /usr/bin/python3 -m shield_vio.ros2.mission_fault_relay --condition clean --output "$out/relay.csv"
start truth /usr/bin/python3 -m shield_vio.ros2.mission_truth --output "$out/evaluation_only/truth.csv"
start bridge ros2 run ros_gz_bridge parameter_bridge \
  '/clock@rosgraph_msgs/msg/Clock[gz.msgs.Clock' \
  '/shield_lab/left/image@sensor_msgs/msg/Image[gz.msgs.Image' \
  '/shield_lab/right/image@sensor_msgs/msg/Image[gz.msgs.Image' \
  '/shield_lab/left/camera_info@sensor_msgs/msg/CameraInfo[gz.msgs.CameraInfo' \
  '/shield_lab/right/camera_info@sensor_msgs/msg/CameraInfo[gz.msgs.CameraInfo' \
  '/shield_lab/scan@sensor_msgs/msg/LaserScan[gz.msgs.LaserScan' \
  '/model/shield_lab_robot/pose@tf2_msgs/msg/TFMessage[gz.msgs.Pose_V'
start gazebo gz sim -v 3 -s -r --headless-rendering "$out/world.sdf"
/usr/bin/python3 -m shield_vio.ros2.relocalization_evidence --output "$out" --duration 70
cleanup
trap - EXIT
python3 - "$src" "$out" <<'PY'
import hashlib,json,sys
from pathlib import Path
src,out=map(Path,sys.argv[1:])
assert hashlib.sha256((src/"map.db").read_bytes()).hexdigest()==json.loads((out/"receipt.json").read_text())["source_map_sha256"]
PY
/usr/bin/python3 -m scripts.evaluate_saved_map_relocalization --source "$src" --trial "$out"
