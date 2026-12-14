#!/usr/bin/env bash
# Ubuntu 24.04 with ROS 2 Jazzy apt repository already configured.
set -eo pipefail
mode="${1:-stereo}"
[[ "$mode" == stereo || "$mode" == openvins ]]
. /etc/os-release
[[ "$ID" == ubuntu && "$VERSION_ID" == 24.04 ]] || { echo "Ubuntu 24.04 required"; exit 2; }
sudo apt-get update
sudo apt-get install -y ros-jazzy-ros-base ros-jazzy-rviz2 ros-jazzy-rtabmap-ros \
  ros-jazzy-nav2-bringup ros-jazzy-navigation2 ros-jazzy-ros-gz \
  python3-opencv python3-numpy python3-yaml python3-pil python3-tk python3-matplotlib git \
  ros-jazzy-ament-cmake-python python3-colcon-common-extensions python3-rosdep
if [[ "$mode" == stereo ]]; then exit 0; fi
sudo apt-get install -y python3-rosdep python3-colcon-common-extensions
source /opt/ros/jazzy/setup.bash
root="$(pwd)"
ws="$(realpath -m "${2:-$HOME/shield_openvins_ws}")"
revision=69488123ed9362dd44b6f28e7f4680abbff1442b
mkdir -p "$ws/src"
repo="$ws/src/open_vins"
if [[ ! -e "$repo" ]]; then
  git init "$repo"
  git -C "$repo" remote add origin https://github.com/rpng/open_vins.git
  git -C "$repo" fetch --depth 1 origin "$revision"
  git -C "$repo" checkout --detach FETCH_HEAD
fi
test "$(git -C "$repo" rev-parse HEAD)" = "$revision"
python3 "$root/scripts/patch_openvins_jazzy.py" "$repo"
if [[ ! -e /etc/ros/rosdep/sources.list.d/20-default.list ]]; then sudo rosdep init; fi
rosdep update
rosdep install --from-paths "$ws/src" --ignore-src --rosdistro jazzy -y
cd "$ws"
colcon build --packages-up-to ov_msckf --parallel-workers 2 --cmake-args -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=OFF
source install/setup.bash
ros2 pkg executables ov_msckf | grep run_subscribe_msckf
printf 'OpenVINS workspace: %s\n' "$ws"
