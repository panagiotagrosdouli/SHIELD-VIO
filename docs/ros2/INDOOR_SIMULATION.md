# Indoor research simulation (ROS 2 Jazzy / Gazebo Harmonic)

**Exploratory engineering extension, not a validated safety controller.**
This is a new opt-in simulator profile; the existing lab world, default launch
arguments, registered fault intervals and paper protocol remain unchanged.
Run with no physical robot drivers or connected motors. No ground truth is
consumed by the estimator, planner, fault relay, dashboard or supervisor.

## Setup and interactive usage

On Ubuntu 24.04 with the ROS 2 Jazzy apt repository configured, clone into the
`src/` directory of a colcon workspace. From the workspace root:

```bash
cd src/SHIELD-VIO
bash scripts/install_live_simulation.sh stereo
cd ../..
source /opt/ros/jazzy/setup.bash
colcon build --packages-select shield_vio
source install/setup.bash
ros2 launch shield_vio simulation.launch.py scene:=indoor
```

The same real Gazebo / RViz / Nav2 processes open with the new two-room
enclosure: contrasting walls, two 1.6 m doorways, utility cabinets and
a collision-enabled prismatic obstacle. The original research robot has
320x240 stereo cameras (20 Hz, 0.12 m baseline), IMU (200 Hz), lidar (10 Hz)
and unchanged chassis geometry. No network assets are needed.

Wait for the operator panel to report ready; send goals in mapped free space
using the Nav2 goal tool in RViz. The panel displays actual estimator pose,
SLAM observations, sensor freshness, SHIELD state, the observed heuristic
health score, visual features, pose covariance trace and requested/applied
velocity. The score is **not a calibrated probability**. Manual blackout and
gyro bias buttons inject faults at sensor input, not display overlays. The
gyro button affects fused VIO, not the stereo-only frontend.

The default frontend is stereo-only RTAB-Map odometry. To attempt the separate
native OpenVINS integration, first build its pinned workspace by running
`bash scripts/install_live_simulation.sh openvins "$HOME/shield_openvins_ws"`
from the repository root, and then launch with:

```bash
ros2 launch shield_vio simulation.launch.py scene:=indoor \
  frontend:=openvins openvins_ws:="$HOME/shield_openvins_ws"
```

This does not establish that OpenVINS initializes, emits accepted fused
odometry or completes a mission. Those are runtime evidence gates.

## Headless smoke and research missions

Run a short clean stereo motion/mapping smoke before the longer experiments:

```bash
ros2 launch shield_vio simulation.launch.py scene:=indoor gui:=false \
  condition:=clean mode:=baseline obstacle:=parked smoke:=true \
  output:="$HOME/shield_vio_runs/indoor-smoke-01"
```

An explicit, fresh output directory is required. The smoke requests a 1 m
estimated-frame Nav2 goal. It must not be interpreted as a full mission.
For a six-goal route that traverses both doors and returns to the start:

```bash
ros2 launch shield_vio simulation.launch.py scene:=indoor gui:=false \
  condition:=fault fault_profile:=camera obstacle:=moving mode:=shield \
  output:="$HOME/shield_vio_runs/indoor-visual-01"
```

All goals are expressed relative to the **estimated initial map pose**, not
the simulator pose. The geometry is nominally traversable, but live SLAM,
costmap exploration, and collision guard may prevent completion.

| Scenario | Condition | Obstacle | Fault profile |
|---|---|---|---|
| Normal | clean | parked | combined (inactive) |
| Dynamic | clean | moving | combined (inactive) |
| Visual | fault | moving | camera |
| Inertial | fault | moving | imu |
| Combined | fault | moving | combined |

Camera blackout remains 25–30 seconds from mission start; gyro bias remains
+0.12 rad/s on z at 55–65 seconds. The schedule uses sensor-source simulated
time. The moving obstacle target alternates every 12 simulated seconds;
parked requests the initial joint position. Actual obstacle motion and actual
fault delivery must be observed separately. No fault schedule enters control.

## Paired experiments and analysis

From the repository root, plan without running anything:

```bash
python -m scripts.run_indoor_matrix --frontend stereo
python -m scripts.run_indoor_matrix --frontend openvins --seeds 1729 1730 1731
```

The stereo plan omits inertial/combined scenarios; OpenVINS plans all five.
Every scenario/appearance seed has a baseline and SHIELD arm, with separate
fresh simulator start and the same independent lidar/command guard. The seeds
change appearance (not physics); do not treat as independent physics draws.

Execute explicitly, serially, on a ROS-equipped machine:

```bash
python -m scripts.run_indoor_matrix --frontend stereo --scenarios normal visual \
  --execute --output results/indoor_exploratory_01
```

Use a new output directory; the runner never merges with existing evidence.
For OpenVINS add `--frontend openvins --openvins-ws /path/to/built/ws`.
Each arm stores a plan manifest, world SHA-256, actual logs, SLAM database,
commands, sensor-fault receipts, and independent truth CSV. Results include
completion, observed motion, initial-aligned pose error, observed command
exposure at >0.5 m position error, hold time and observability. The arm is
not eligible for paired inference unless it completed, the runner exited
successfully, the map/database are present, required faults and obstacle motion
are observed, and at least 90% of mission time is supported by pose data.
OpenVINS arms additionally require accepted fused odometry.

A failed or missing arm retains its diagnostics; the pair's exposure difference
is null. Paired differences are **descriptive**, not causal superiority or
physical collision safety. A camera hold/resume result is not global
relocalization. The existing supervisor has no calibrated predictor, so do not
report lead time/calibration claims from these telemetry values. The separate
frozen paper evaluation remains authoritative.

For a single completed source-run arm, pass its actual shell return code to
the auditor:

```bash
python -m scripts.evaluate_indoor_mission --run /path/to/arm --exit-code 0
```

Use the actual exit code (not a guessed zero). The new CI smoke is a separately
bounded engineering check for a completed action, independent displacement
>=0.5 m, observed mapping and an intact database. It cannot prove OpenVINS,
full-route completion, fault recovery, or safety.

## Verification boundary

The indoor scene has deterministic offline tests for world generation,
collision geometry, route clearance, sensor compatibility, fault selection,
matched plan manifests and suppression of incomplete-pair differences.
Those tests do not run the Gazebo physics/rendering engine or ROS graph.
Only actual successful runtime artifacts establish those additional milestones.
