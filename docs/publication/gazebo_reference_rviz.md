# Archived measured Gazebo reference in ROS 2 / RViz

A read-only visualization interface for the measured model-origin trajectory from successful moving Gazebo capture 49243480418, artifact 16729633391. CI verifies the complete archive digest and internal model-pose file hash, source-time support, quaternion norms and acquisition path length, then compares every received PoseStamped to the source over real ROS 2 DDS. No new physics run, estimator outputs, predictor, commands or live hardware. RViz configuration provided but GUI rendering not tested in CI. Timestamps remain original simulator times, not wall-clock availability. Topic is deliberately evaluation-only and must never feed localization or risk prediction.

With ROS 2 Jazzy and RViz installed, extract the reviewed archive in source/ and run from repo root in an isolated domain:

```bash
source /opt/ros/jazzy/setup.bash
export ROS_DOMAIN_ID=75 ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST
export PYTHONPATH="$PWD:$PYTHONPATH"
/usr/bin/python3 -m scripts.publish_gazebo_reference_path --capture source/capture
```

In another terminal with the same ROS environment and domain:

```bash
rviz2 -d assets/rviz/gazebo_reference.rviz
```

Reference is the Gazebo model origin, not the IMU origin; future estimator traces need explicit frame alignment before comparison. No synthetic estimated path is displayed.
