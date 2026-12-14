# Live ROS 2 Gazebo Harmonic sensor-driven mission

This is **not an offline replay**. Three fresh physics simulations use the V3 textured supported chassis, rendered stereo/IMU messages over ROS2 DDS, wheel-odometry straight goal controller and actual ROS2 SHIELD command gate. The source time of synchronized live image pairs drives a 12 s mission. Pixel blackout is injected into the live health input during [4,7) s; raw Gazebo images remain available. Health computes contrast and acceleration-norm proxies from actual sensor measurements; no direct fault flag is passed to the proxy or controller. The heuristic risk field is not a calibrated failure probability. Zero covariance is an unused placeholder because no estimator is running. The no-shield control intentionally bypasses the gate only in an isolated simulator. Separate independent Gazebo model pose is recorded strictly for evaluation, not used to arm, select commands or compute health. Clean shield and blackout bypass should reach 0.85 m; shield blackout should move then halt and stay stopped. Fixed engineering smoke gates, no statistical or physical safety claim, no Nav2, no VIO, no learned predictor, no hardware.

## Run locally

Ubuntu 24.04 with ROS2 Jazzy and Gazebo Harmonic packages from workflow; from repository root:

```bash
SHIELD_GUI=1 bash scripts/run_live_gazebo_mission.sh blackout_shield
```

This launches real Gazebo GUI, ros_gz_bridge and the gate; motion is automatic. Set SHIELD_GUI=0 for headless. Never connect hardware or remap simulator motor topic. Each case uses its own ROS domain and Gazebo partition. Run all three cases and evaluate:

```bash
for case in clean_shield blackout_bypass blackout_shield; do
  bash scripts/run_live_gazebo_mission.sh "$case"
done
python -m scripts.audit_live_gazebo_mission --root live_results
```

Archive logs, actual camera screenshots and live sensor/control/ground-truth CSV. GUI option is supplied for local use, not GUI-tested by this workflow. Next separate milestone is online VIO integration, not using the offline OpenVINS trajectory as live estimates.
