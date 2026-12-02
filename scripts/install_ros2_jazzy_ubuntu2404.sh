#!/usr/bin/env bash
# Install ROS 2 Jazzy, Gazebo Harmonic integration, Nav2 and build dependencies.
set -euo pipefail
if [[ "$(. /etc/os-release && echo "$VERSION_ID")" != "24.04" ]]; then
  echo "This installer targets Ubuntu 24.04 Noble; current OS is not supported." >&2
  exit 2
fi
if [[ "$(id -u)" -ne 0 ]]; then
  echo "Run with sudo: sudo bash scripts/install_ros2_jazzy_ubuntu2404.sh" >&2
  exit 2
fi
export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y software-properties-common curl gnupg lsb-release
add-apt-repository -y universe
curl -fsSL https://raw.githubusercontent.com/ros/rosdistro/master/ros.key -o /usr/share/keyrings/ros-archive-keyring.gpg
echo "deb [arch=$(dpkg --print-architecture) signed-by=/usr/share/keyrings/ros-archive-keyring.gpg] http://packages.ros.org/ros2/ubuntu $(. /etc/os-release && echo "$UBUNTU_CODENAME") main" > /etc/apt/sources.list.d/ros2.list
apt-get update
apt-get install -y ros-jazzy-desktop ros-jazzy-ros-gz ros-jazzy-navigation2 ros-jazzy-nav2-bringup \
  ros-jazzy-cv-bridge ros-jazzy-message-filters ros-jazzy-tf2-ros ros-jazzy-xacro \
  python3-colcon-common-extensions python3-rosdep python3-vcstool python3-opencv python3-pip python3-setuptools
if [[ ! -f /etc/ros/rosdep/sources.list.d/20-default.list ]]; then
  rosdep init
fi
rosdep update
