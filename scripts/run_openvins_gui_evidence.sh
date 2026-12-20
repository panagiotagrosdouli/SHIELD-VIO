#!/usr/bin/env bash
# Simulator-only desktop test. Run under a dedicated Xvfb display.
set -eo pipefail
out="$(realpath -m "$1")"
ws="$(realpath "$2")"
mkdir -p "$out"
[[ ! -e "$out/session" ]]
[[ -n "${DISPLAY:-}" ]]
export LIBGL_ALWAYS_SOFTWARE=1 QT_X11_NO_MITSHM=1
export SHIELD_LIVE_ODOM_GUARD=1 SHIELD_MISSION_SEED=1729
openbox > "$out/openbox.log" 2>&1 &
wm=$!
runner= recorder= goal=
cleanup() {
  if [[ -n "$goal" ]]; then kill -TERM "$goal" 2>/dev/null || true; wait "$goal" 2>/dev/null || true; fi
  if [[ -n "$recorder" ]]; then kill -INT "$recorder" 2>/dev/null || true; wait "$recorder" 2>/dev/null || true; fi
  if [[ -n "$runner" ]]; then kill -TERM "$runner" 2>/dev/null || true; wait "$runner" 2>/dev/null || true; fi
  kill -TERM "$wm" 2>/dev/null || true
  wait "$wm" 2>/dev/null || true
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
bash scripts/run_live_vio_mission.sh manual shield "$out/session" "$ws" --interactive > "$out/session.log" 2>&1 &
runner=$!
ready=false
for _ in $(seq 1 420); do
  kill -0 "$runner" 2>/dev/null || break
  xwininfo -root -tree > "$out/window-tree-current.txt" || true
  if [[ -s "$out/session/mission.json" ]] && /usr/bin/python3 -c 'import json,sys; assert json.load(open(sys.argv[1])).get("mission_started")' "$out/session/mission.json" 2>/dev/null; then
    ready=true
    break
  fi
  sleep 1
done
xwininfo -root -tree > "$out/window-tree.txt" || true
import -window root "$out/desktop-startup.png" || true
test "$ready" = true
# Window evidence is required independently of the ROS readiness result.
for app in "Gazebo Sim" "RViz" "SHIELD-VIO | Live simulator"; do
  pattern="$app"
  if [[ "$app" == "SHIELD-VIO | Live simulator" ]]; then pattern='^SHIELD-VIO \| Live simulator$'; fi
  id=$(xdotool search --onlyvisible --name "$pattern" | tail -1 || true)
  test -n "$id"
  case "$app" in
    "Gazebo Sim") file=gazebo; x=0; y=0;;
    RViz) file=rviz; x=960; y=0;;
    *) file=panel; x=0; y=760;;
  esac
  xdotool windowmove "$id" "$x" "$y" || true
  if [[ "$file" != panel ]]; then xdotool windowsize "$id" 950 740 || true; fi
  xdotool windowraise "$id"
  sleep 1
  import -window "$id" "$out/$file.png"
  test -s "$out/$file.png"
done
source /opt/ros/jazzy/setup.bash
source "$ws/install/setup.bash"
export ROS_DOMAIN_ID=83 ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST PYTHONPATH="$PWD:${PYTHONPATH:-}"
# Capture the actual X11 framebuffer, no generated or replayed animation.
ffmpeg -hide_banner -loglevel warning -y -f x11grab -framerate 10 -video_size 1920x1080 \
  -i "$DISPLAY" -an -c:v libx264 -preset ultrafast -crf 26 -pix_fmt yuv420p -movflags +faststart \
  "$out/openvins-gazebo-rviz.mp4" > "$out/ffmpeg.log" 2>&1 &
recorder=$!
sleep 2
kill -0 "$recorder"
timeout --signal=TERM --kill-after=10s 420s /usr/bin/python3 -m shield_vio.ros2.mission_nav2 --smoke --deadline 60 \
  --output "$out/navigation_smoke.json" > "$out/navigation_smoke.log" 2>&1 &
goal=$!
status=0
wait "$goal" || status=$?
goal=
printf '%s\n' "$status" > "$out/navigation-exit-code.txt"
import -window root "$out/desktop-after-goal.png" || true
sleep 2
kill -INT "$recorder" 2>/dev/null || true
wait "$recorder" || true
recorder=
# Stop the simulation and flush its independent truth and SLAM logs.
kill -TERM "$runner" 2>/dev/null || true
wait "$runner" || true
runner=
ffprobe -v error -select_streams v:0 -show_entries stream=codec_name,width,height,nb_frames \
  -show_entries format=duration -of json "$out/openvins-gazebo-rviz.mp4" > "$out/video-probe.json"
/usr/bin/python3 -m scripts.verify_openvins_gui --root "$out"
test "$status" = 0
