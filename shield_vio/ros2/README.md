# ROS 2 Jazzy research robot interface

Target: TurtleBot 4, Gazebo Harmonic and eventually the physical robot. No physical robot connected or validated. This is a command-gate prototype, not a certified safety controller. Run only on an isolated ROS domain with simulator or disconnected drives. Default output /shield_vio/sim_cmd_vel deliberately does not command a base.

```bash
source /opt/ros/jazzy/setup.bash
export ROS_DOMAIN_ID=71
export PYTHONPATH="$PWD:$PYTHONPATH"
export ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST
/usr/bin/python3 -m shield_vio.ros2.robot_gate_node
# In another terminal with same environment:
/usr/bin/python3 -m scripts.ros2_gate_smoke
```

Input /shield_vio/cmd_vel_in uses TwistStamped; /shield_vio/health uses std_msgs/String containing exactly stamp_ns (ROS clock integer nanoseconds), risk, covariance_trace, visual_quality, imu_health. Only external health signals accepted; synthetic smoke health is not a VIO predictor. Inputs expire after 250 ms; steady clock watchdog ticks at 20 Hz. Source timestamps must strictly increase, be nonfuture and no older than 250 ms on receipt; source age consumes the same watchdog budget. Use wall-clock ROS timestamps for these isolated tests. Nonfinite, malformed, missing or stale input disarms. Explicit Trigger arm service requires fresh zero command and healthy state. Stop states latch disarm; no automatic recovery movement. Linear and angular caps 0.15 m/s and 0.5 rad/s before speed scaling. These are experimental limits, not established safe braking distances.

Official TurtleBot 4 simulator: https://turtlebot.github.io/turtlebot4-user-manual/software/turtlebot4_simulator.html . Install using vendor Jazzy instructions. Inspect namespaced controller topics and types before remapping; no automatic connection to robot. Next: simulator integration with Nav2 command routing and independent collision monitor; camera/IMU to estimator, measured real health; test emergency stop and base-level watchdog independently. Physical trials require lab supervision, physical emergency stop, independent base watchdog and obstacle protection, sole command authority and verified stopping distance. Process death/network loss cannot be made safe by this node alone. Do not connect real motors with this prototype.

## Gazebo lab wheel test

The self-contained SDF at assets/simulation/shield_lab_robot.sdf is a generic differential-drive research model, not an official TurtleBot 4 model. The Gazebo Harmonic CI test uses the real physics server and ros_gz_bridge, reports wheel odometry during normal, slow, stop, latched and watchdog phases, and never forwards to physical hardware. Synthetic health only; wheel odometry is not independent ground truth. No real camera, IMU, OpenVINS or Nav2 in this smoke. See workflow ros2-gazebo-lab.yml for exact isolated launch. References: https://gazebosim.org/docs/harmonic/ros2_integration/ and https://gazebosim.org/api/sim/8/classgz_1_1sim_1_1systems_1_1DiffDrive.html .

## Real stereo SLAM extension (RTAB-Map, experimental)

This optional read-only path uses the upstream RTAB-Map graph optimizer and
appearance-based loop closure, not the internal ESKF or a synthetic trajectory.
No motion command or SHIELD health message is published. This is **stereo visual
SLAM**, not visual–inertial SLAM unless a separately running, validated external
VIO frontend supplies odometry. No new performance or safety claim is made.

### Installation (Ubuntu 24.04 / ROS 2 Jazzy)

```bash
sudo apt install ros-jazzy-rtabmap-ros ros-jazzy-rviz2 python3-opencv python3-numpy python3-yaml
source /opt/ros/jazzy/setup.bash
export ROS_DOMAIN_ID=77
export ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST
export PYTHONPATH="$PWD:$PYTHONPATH"
```

All terminals must use the same environment, from the repository root.
Use the system Python; do not shadow ROS packages with an unrelated virtualenv.
Stop other SLAM/TF authorities and physical drivers.

### Run with a real stereo camera or a calibrated ROS bag

The four default inputs are /stereo/{left,right}/image_rect and
/stereo/{left,right}/camera_info. Remap the launch arguments to your driver.
The images and CameraInfo must be rectified and exactly timestamp matched;
right P[3] must encode the metric baseline. Publish calibrated static TF
base_link → camera optical frames. Start with a new database path.

```bash
ros2 launch "$PWD/shield_vio/ros2/stereo_slam.launch.py" database:=/tmp/shield-run01.db viz:=true
```

For bag playback add use_sim_time:=true and run ros2 bag play BAG --clock.
For non-exact timing, approx_sync:=true is available with a requested 15 ms
maximum interval; audit actual pairing and clock offsets before using it.

### Real EuRoC development replay (stereo visual baseline)

Use a local registered development sequence (e.g. MH_02_easy). No ground truth
is loaded by the replay, and the original source nanoseconds are preserved.
The replay uses source T_BS and intrinsics to rectify stereo with OpenCV and
publish CameraInfo and static body-to-rectified-optical TF. The body frame
is EuRoC's calibrated body, named base_link for this run; it is not a
TurtleBot mounting frame. Use a fresh domain and database for each run.

Terminal 1:
```bash
ros2 launch "$PWD/shield_vio/ros2/stereo_slam.launch.py" use_sim_time:=true database:=/tmp/mh02-slam.db
```

Terminal 2 (start before replay; choose wall duration longer than replay):
```bash
/usr/bin/python3 -m shield_vio.ros2.slam_evidence --output results/slam/mh02 --duration 600 --require-loop
```

Terminal 3:
```bash
/usr/bin/python3 -m shield_vio.ros2.euroc_stereo_replay data/euroc/MH_02_easy --rate 0.5
```

After replay and evidence capture finish, stop SLAM gracefully to save its
database. Inspect /shield_slam/mapGraph, /shield_slam/mapPath,
/shield_slam/cloud_map and /shield_slam/map (when available). In RViz set
Fixed Frame to map and add PointCloud2, Path, Map and TF displays.
A 3D cloud is not automatically a valid 2D navigation costmap, especially
without gravity alignment. Mapping and loop-closure observation are checked
separately. A missing loop is a failed loop-required run, not fabricated.
The evidence report counts reported loop pairs (not ground-truth verified
closures), graph nodes and cloud points (not point accuracy). The graph CSV
is the last received optimized graph with node stamps when Info was observed;
online_map_pose is an online estimate, not the final optimized trajectory.
Keep the database and raw logs. Replay pacing is reconstructed, not original
arrival timing. IMU is deliberately not consumed in this baseline.

### Matched offline accuracy evaluation

After capture, run (only on designated development data):

```bash
python -m scripts.evaluate_ros2_slam --sequence data/euroc/MH_02_easy --evidence results/slam/mh02 --output results/slam/mh02/accuracy.json
```

This evaluator compares the raw local odometry and the last optimized graph on
exactly shared camera-source nanoseconds, using independent EuRoC ground truth
only offline. Ground-truth interpolation refuses brackets above 20 ms. Reports
metric rigid alignment without scale, positional ATE, source coverage and
1 s relative displacement error (50 ms interval tolerance). The latter is a
position-only metric, not full SE(3) relative pose error. Missing graph
timestamps are reported, not reconstructed. Evaluation assumes both inputs
represent the same calibrated body origin; external VIO runs require verification
of that contract first.

### OpenVINS integration contract

Start OpenVINS independently with its original raw stereo/IMU calibration;
do not feed the rectified camera messages into an unmodified raw-camera
calibration. Provide a nav_msgs/Odometry stream stamped at the synchronized
camera time and expressed in the configured odom frame, with child_frame_id
equal to base_frame (transform pose and covariance correctly if needed).
Provide the corresponding odom → base_frame TF from exactly one authority.
RTAB-Map supplies map → odom; never replace the local continuous odometry
with graph-corrected jumps. Set external_odom:=/your/vio/odom and use the same
body frame and clock. The launch then disables RTAB-Map stereo odometry.
For the evidence recorder set --odom-topic to the same topic.
This is an external odometry interface, not a live OpenVINS adapter or a
validated tightly coupled SLAM implementation. No fake health scores are
generated and the existing command gate remains isolated.

### Saved-map localization

After mapping has exited cleanly, use mode:=localization with its existing
database (copy the database first to preserve the mapping artifact). The
launch refuses existing databases in mapping mode and never passes the
upstream delete-database flag. Relocalization is not an automatic recovery
or permission to move. The default names are map, odom and base_link;
do not run another publisher for those transforms in parallel.

### Automated real-data run

The workflow [ros2-real-stereo-slam.yml](../../.github/workflows/ros2-real-stereo-slam.yml)
runs the registered MH_02_easy development source on ROS 2 Jazzy, records actual
RTAB-Map outputs, requires a reported loop and a nonempty mapped cloud, checks
SQLite integrity and evaluates shared source timestamps. Logs and database are
retained as artifacts even if the run fails. A successful run would still be a
single exploratory development result, not confirmation of generalization or
physical safety.

### Evidence and next gates

* Keep the development/held-out split frozen. Do not fit risk models on
  held-out data or count correlated frames as independent experiments.
* Before accuracy claims, evaluate source-time-matched body positions against
  independent ground truth with metric SE(3) alignment (no scale correction),
  ATE, RPE at stated time intervals and coverage; compare raw odometry and the
  optimized graph on common timestamps. Do not silently fill missing stamps.
* Inspect loop closures and false matches independently; test repeat visits,
  low texture, dynamic scenes, IMU degradation and tracking loss. Compare with
  loop closure disabled under matched input and configuration.
* ROS Jazzy runtime, real-data graph, live OpenVINS, Gazebo integration,
  Nav2 routing and physical operation remain separate verification gates.
  Keep all motors disconnected; retain the existing command-gate isolation.

Upstream: https://github.com/introlab/rtabmap_ros and
https://index.ros.org/p/rtabmap_launch/ .

## Live Gazebo Harmonic stereo SLAM

The [simulation workflow](../../.github/workflows/gazebo-real-stereo-slam.yml)
starts the actual Gazebo physics and OGRE2 rendering server, ROS-Gazebo
bridge, calibrated exact-time stereo bridge and RTAB-Map simultaneously.
The existing moving bench drives the generic research robot (not TurtleBot 4)
only in an isolated simulator domain. The stereo bridge derives the 0.12 m
baseline and model-origin optical transforms from the generated SDF.
IMU is captured but not fused by this stereo baseline. Model truth is saved
separately and used only after SLAM stops. The workflow retains images, IMU,
commands, world, logs, database, graph and matched accuracy results. The
short motion profile does not guarantee a loop; this mapping smoke requires
geometry and at least three graph nodes, not a loop. A repeat-visit mission,
external OpenVINS, Nav2 and risk-aware autonomous control remain separate
gates. Do not interpret simulator commands as physical safety validation.

## Live visual–inertial autonomous mission (experimental)

The [matched mission workflow](../../.github/workflows/live-vio-nav2-mission.yml)
builds the pinned upstream OpenVINS revision on ROS 2 Jazzy, then runs the real
subscriber against live Gazebo Harmonic sensor messages. It is not a bag replay.
The adapter preserves OpenVINS odometry stamps, twist and covariance and
renames global/imu to odom/base_link (IMU-origin frame). RTAB-Map performs
visual pose-graph SLAM with a lidar-derived 2D navigation grid; Nav2 uses that
grid and live scan, not ground truth or a prebuilt map. A larger textured
enclosure and a joint-controlled collision obstacle supply a repeatable scene.

Four independent restarts are specified: clean/fault × baseline/shield.
Each arm requests eight Nav2 goals (two circuits); the fault schedule starts
at the mission clock, blacking both cameras at 25–30 s and adding 0.12 rad/s
gyro-z bias at 55–65 s. The obstacle target alternates every 12 s.
The simulator-only supervisor is sole velocity publisher to the Gazebo bridge.
Both arms retain the same independent lidar/command watchdog and speed caps.
SHIELD mode additionally gates graph images on observed quality/covariance,
slows or holds commands, and resumes only after fresh observations and dwell;
Nav2 retries failed goals. No injection schedule or truth enters the supervisor.
This is a heuristic policy, not the frozen calibrated predictor. It neither
edits loop-closure constraints nor guarantees relocalization; automatic
hold/resume/replan and RTAB-Map's normal place recognition are provided.

The evaluator stores truth separately and applies a fixed initial rigid
alignment to IMU-origin odometry, reports observation coverage, command
exposure above 0.5 m error, completion, reported loops, and fault counts.
A protection difference is suppressed unless both arms finish with >=90%
supported time and (fault arms) observed injections. No collision or
generalization claim follows. One seed per arm is exploratory.
Run locally only with disconnected drives and no physical drivers, after
building the pinned OpenVINS ROS2 workspace:
```bash
bash scripts/run_live_vio_mission.sh fault shield results/mission-fault-shield /path/to/openvins_ws
```
For the full comparison use GitHub Actions. Failures are retained; do not
interpret merged source as verified execution. Thresholds, rig intrinsics and
startup observability need independent runtime validation.

## Interactive Gazebo / RViz / operator panel

Ubuntu 24.04 desktop with ROS 2 Jazzy apt sources, isolated ROS domain and no
physical robot drivers. Install the stereo frontend and GUI dependencies:
```bash
bash scripts/install_live_simulation.sh stereo
bash scripts/run_live_vio_mission.sh manual shield results/gui-stereo - --interactive --stereo
```
For the full native OpenVINS frontend:
```bash
bash scripts/install_live_simulation.sh openvins "$HOME/shield_openvins_ws"
bash scripts/run_live_vio_mission.sh manual shield results/gui-vio "$HOME/shield_openvins_ws" --interactive
```
Use a fresh output directory for each run. Stereo mode uses upstream RTAB-Map
visual odometry only, not IMU fusion; OpenVINS mode is separate and explicit.
The same graph gate, Nav2 and simulator-only supervisor are used in both.
Gazebo opens the actual 3D world, RViz displays the live grid, costmaps, camera,
scan, path and TF, and the Tk panel shows observed estimator/SLAM status.
After the panel reports Ready, use the Nav2 Goal tool in RViz to set a goal
in mapped free space. No automated goals are sent in interactive mode.
The manual fault condition permits source-time-bounded camera blackout
(5 simulated seconds) and gyro bias (10 simulated seconds), and clear fault.
Gyro bias is not fused by the stereo frontend. The scheduled clean/fault
comparison ignores manual fault messages and disables operator controls.
HOLD / Release controls are experimental supervisory commands, not physical
emergency stops. Closing a GUI or interrupting the runner ends the session.
Evidence and logs are stored under the requested directory. A missing map or
not-ready session is a failure, not evidence of successful navigation.

The separate [GUI workflow](../../.github/workflows/interactive-simulation-gui.yml)
runs the actual Gazebo, RViz and operator panel under Xvfb with the stereo
frontend; captures the real desktop and window tree; and checks live readiness.
Screenshots taken before readiness or on failure are diagnostic only.
It does not establish successful full OpenVINS fusion or manual goal execution.

### Runtime repair following PR 206
The first desktop trial captured 1559 calibrated stereo pairs and real stereo
odometry, but mapping was blocked by incompatible odometry reliability QoS.
The pinned OpenVINS build also failed on a removed tf2_geometry_msgs header.
The Jazzy-only header compatibility script, sensor QoS and stereo packet-to-scan
synchronization are repaired here; subsequent runtime checks remain mandatory.
No failed screenshot or map is promoted to a successful result.

### Bounded shutdown and evidence preservation
The standalone Gazebo and EuRoC jobs use separate process groups and explicit
SIGTERM handling in the evidence recorder. Shutdown has a deadline; forced
termination is reported as failure, not success. The database integrity and
existing mapping/loop criteria remain required. This is a lifecycle repair,
not a claim that the current runs have completed or that their maps are valid.

### GUI readiness versus verified motion
Run 49260469129 produced a real RViz occupancy map with 19,870 observed cells,
124 synchronized stereo pairs and one retained graph node. The desktop and
Nav2 action server appeared, but no goal was executed; the lifecycle manager
was interrupted during activation. This is initial map/GUI evidence only.
The next GUI gate queries the Nav2 lifecycle manager's is_active service,
sends one 1 m goal using estimated map TF, and checks its action result,
applied commands, >=0.5 m independently observed simulator displacement and
>=3 mapped graph nodes. It records individual window screenshots. Ground
truth remains offline-only. This smoke uses stereo odometry and does not
establish OpenVINS accuracy, loop closure or protection efficacy.

### Additional observed failures
The latest OpenVINS build (49260469093) reached the image_transport header,
which is now .hpp on Jazzy. The compatibility script also normalizes the
message_filters includes verified in the Jazzy upstream tree. The registered
EuRoC converter preserves OpenVINS's radtan spelling, which is equivalent to
ASL radial-tangential. Both spellings now pass the same rectification test;
other distortion models remain rejected. The separate moving Gazebo artifact
16737044049 contains six mapped graph nodes and 1,018 cloud points, but only
five source-matched accuracy samples and later failed registrations. Do not
claim accuracy or a verified loop from this result.

### Visible ROS 2 simulation and recording
RViz now renders the SDF chassis, wheels, estimated heading and supervisor
state on /mission/robot_visual (MarkerArray). It uses estimated base_link TF,
never Gazebo truth, and is visualization-only. The robot's actual physical
motion remains in Gazebo. The desktop recording workflow uses Xvfb, Openbox
and FFmpeg to capture the real ROS 2 applications side by side, including
startup and one requested Nav2 goal. Video is diagnostic if readiness or
motion fails; see navigation_evidence.json before interpreting it.

### Lifecycle readiness probe
Run 49262083874 showed all managed Nav2 nodes becoming active in the actual
Nav2 log, but the client-side manager Trigger probe did not become ready.
The mission now checks the lifecycle GetState service of each navigation-critical
node directly, with bounded pending requests and fresh ACTIVE responses.
This retains the requirement of active navigation, map, TF, clock, and a real
completed goal. The recorded video can still be diagnostic on failure.

### Recorded diagnostic desktop
Run 49262797168 produced a valid 200 s MP4 (artifact 16739391570) showing
Gazebo, RViz2 with estimated robot marker and SHIELD panel, 1,795 synchronized
stereo pairs and initial occupancy (19,869 observed cells). Nav2 logs show
managed nodes active, but the readiness client timed out before sending a
goal. The runner exited and the recorder printed a secondary kill error.
The recorder now checks process existence quietly, reports the exit code,
preserves a screenshot while windows exist, and writes recording_status.json.
TF diagnostics are evaluated independently of the lifecycle gate. A valid
video does not turn a failed navigation gate into success.

### Native ROS 2 package (Jazzy)
From an Ubuntu 24.04 workspace, put this repository in src/SHIELD-VIO,
install runtime dependencies with scripts/install_live_simulation.sh stereo,
source /opt/ros/jazzy/setup.bash, then run:

```bash
colcon build --packages-select shield_vio
source install/setup.bash
ros2 pkg executables shield_vio
ros2 launch shield_vio simulation.launch.py
```

The native launch runs the same simulator-only orchestration with installed
assets and Python modules. Use frontend:=openvins openvins_ws:=/path/to/ws
for the optional separately built OpenVINS overlay; default stereo is not
visual-inertial fusion. Use gui:=false condition:=clean for headless missions.
Use a new output:=/absolute/path for each run. ROS_DOMAIN_ID=83, localhost
communication, and a private Gazebo partition are enforced by the runner.
The package does not start physical robot drivers. Native package discovery
and live ROS graph are separate checks from successful navigation.

### OpenVINS corrected-state runtime repair
Actual matched artifact 16739338196 shows successful static initialization,
2,835 synchronized stereo pairs in clean/baseline, IMU callbacks and ZUPT
updates, but zero accepted odometry and no map. The pinned ROS2 upstream
patch now exports the camera-corrected fused filter pose, pose covariance and
body-frame filter velocity on shield_fused_odom, with serialized updates.
Angular rate is a causal difference of corrected rotations, with unknown
angular covariance marked large; no ground truth or stereo fallback is used.
Adapter logs distinguish corrected, propagated and pose messages and rejection
causes. The 60 ms graph fusion bound is for scan/odometry association only;
stereo_sync remains exact. New runtime validation remains required.

### Stronger exploratory mission evidence
The independent SQLite audit of real EuRoC artifact 16738996957 found an intact
150-node RTAB-Map database with 20 global and 10 local spatial closure
constraints (distinct undirected links). The run failed to export optimized
trajectory CSV; accuracy remains unvalidated. Fix the separate shell-step
helper sourcing and checkpoint live graph evidence every two seconds.
Matched simulation now additionally records actual moving obstacle link poses,
raw versus injected sensor values, and measured camera-fault hold/resume
latency. Recovery here means renewed healthy command execution, not proven
global relocalization. Require observed obstacle motion, fused-state messages,
intact databases, clean-arm global loop constraints, paired fault delivery and
camera hold/resume. These are exploratory engineering gates, not statistical
proof of superiority or the frozen paper protocol.


## Indoor research simulation (opt-in)

The new exploratory profile adds a two-room scene with doorways, cabinets, a
physical moving obstacle, six-goal autonomous navigation and separate visual
or inertial fault scenarios. Existing lab defaults and paper protocols remain
unchanged. After the same native ROS 2 installation:

```bash
ros2 launch shield_vio simulation.launch.py scene:=indoor
```

See [indoor simulation instructions](../../docs/ros2/INDOOR_SIMULATION.md)
for smoke validation, frontend-specific paired experiments, offline evidence
gates and limitations. The live health score is heuristic, not a calibrated
failure probability. The new profile must pass its own runtime checks.
