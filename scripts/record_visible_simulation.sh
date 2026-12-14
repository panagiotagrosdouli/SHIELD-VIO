#!/usr/bin/env bash
# Capture real desktop pixels, not a reconstruction from logs.
set -eo pipefail
out="$1"
source /opt/ros/jazzy/setup.bash
export ROS_DOMAIN_ID=83 ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST PYTHONPATH="$PWD:$PYTHONPATH"
openbox >"$out/window-manager.log" 2>&1 &
wm=$!
bash scripts/run_live_vio_mission.sh manual shield "$out/session" - --interactive --stereo >"$out/session.log" 2>&1 &
runner=$!
ffmpeg -hide_banner -loglevel warning -y -f x11grab -video_size 1920x1080 -framerate 10 -i "$DISPLAY" -c:v libx264 -preset ultrafast -crf 26 -pix_fmt yuv420p -movflags +faststart "$out/ros2-simulation.mp4" >"$out/recording.log" 2>&1 &
video=$!
cleanup() {
  kill -INT "$video" 2>/dev/null || true
  wait "$video" 2>/dev/null || true
  kill -TERM "$runner" 2>/dev/null || true
  wait "$runner" 2>/dev/null || true
  kill -TERM "$wm" 2>/dev/null || true
}
trap cleanup EXIT
arrange() {
  local name="$1" x="$2" y="$3" w="$4" h="$5" id
  id=$(xdotool search --onlyvisible --name "$name" | tail -1 || true)
  [[ -n "$id" ]] || return 1
  xdotool windowsize "$id" "$w" "$h" windowmove "$id" "$x" "$y" windowraise "$id"
}
ready=false
runner_status=0
captured=false
for _ in $(seq 1 200); do
  if ! kill -0 "$runner" 2>/dev/null; then
    wait "$runner" || runner_status=$?
    echo "Simulation runner exited before readiness (status=$runner_status)" >&2
    break
  fi
  arrange "Gazebo Sim" 0 30 970 1000 || true
  arrange "RViz" 975 30 935 690 || true
  arrange "SHIELD-VIO | Live simulator" 1150 740 600 325 || true
  if [[ "$captured" == false ]] && xdotool search --onlyvisible --name "Gazebo Sim" >/dev/null 2>&1 && xdotool search --onlyvisible --name "RViz" >/dev/null 2>&1 && xdotool search --onlyvisible --name "SHIELD-VIO | Live simulator" >/dev/null 2>&1; then
    sleep 2
    if import -window root "$out/desktop.png"; then captured=true; fi
  fi
  if [[ -s "$out/session/mission.json" ]] && /usr/bin/python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); sys.exit(not (d.get("mission_started") and d.get("last_readiness",{}).get("lifecycle_active")))' "$out/session/mission.json"; then
    ready=true
    # Keep several seconds of visible, initialized desktop before the action.
    sleep 3
    break
  fi
  sleep 1
done
if [[ "$ready" == true ]]; then
  import -window root "$out/desktop.png" || true
fi
status=1
if [[ "$ready" == true ]]; then
  status=0
  timeout --signal=TERM --kill-after=10s 240s /usr/bin/python3 -m shield_vio.ros2.mission_nav2 --smoke --deadline 60 --output "$out/navigation_smoke.json" >"$out/navigation_smoke.log" 2>&1 || status=$?
  import -window root "$out/desktop-after-goal.png" || true
fi
cleanup
trap - EXIT
ffprobe -v error -show_entries format=duration,size -of json "$out/ros2-simulation.mp4" >"$out/video_metadata.json"
if [[ "$ready" == true ]]; then
  /usr/bin/python3 -m scripts.verify_gui_motion --root "$out" || status=1
else
  echo "Navigation readiness not reached; recorded video is diagnostic." >&2
  if [[ -f "$out/session/mission.json" ]]; then cat "$out/session/mission.json"; fi
fi
printf '{"ready":%s,"runner_exit_before_readiness":%s,"navigation_gate_exit":%s,"diagnostic_only":%s}\n' "$ready" "$runner_status" "$status" "$([[ "$status" == 0 ]] && echo false || echo true)" > "$out/recording_status.json"
exit "$status"
