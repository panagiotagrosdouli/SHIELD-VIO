# Reproducible ROS 2 Jazzy / Ubuntu 24.04 / Gazebo Harmonic development image.
FROM ros:jazzy-desktop
ENV DEBIAN_FRONTEND=noninteractive ROS_DISTRO=jazzy ROS_DOMAIN_ID=42 QT_X11_NO_MITSHM=1 LIBGL_ALWAYS_SOFTWARE=1
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential cmake git python3-pip python3-venv python3-setuptools python3-colcon-common-extensions \
    python3-rosdep python3-vcstool python3-opencv python3-yaml \
    ros-jazzy-navigation2 ros-jazzy-nav2-bringup ros-jazzy-ros-gz \
    ros-jazzy-cv-bridge ros-jazzy-message-filters ros-jazzy-tf2-ros \
    ros-jazzy-vision-opencv ros-jazzy-xacro ros-jazzy-rviz2 \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /workspace/shield-vio
COPY . /workspace/shield-vio
RUN python3 -m pip install --break-system-packages -e '.[dev,dataset]'
RUN if [ ! -f /etc/ros/rosdep/sources.list.d/20-default.list ]; then rosdep init; fi && rosdep update
RUN . /opt/ros/jazzy/setup.sh && rosdep install -y --from-paths ros2_ws/src --ignore-src --rosdistro jazzy
RUN . /opt/ros/jazzy/setup.sh && colcon build --base-paths ros2_ws/src --symlink-install
COPY docker/ros_entrypoint.sh /ros_entrypoint.sh
RUN chmod +x /ros_entrypoint.sh
ENTRYPOINT ["/ros_entrypoint.sh"]
CMD ["bash"]
