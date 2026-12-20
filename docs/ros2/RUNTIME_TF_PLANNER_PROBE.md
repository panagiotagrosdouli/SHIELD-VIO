# Live recovery TF + Nav2 planner probe

This separate ROS 2 Jazzy / Gazebo experiment is chained after a successful
continuous epoch replay, or can be dispatched manually. It repeats actual
OpenVINS stop/relaunch and independent RTAB-Map saved-map localization. No
velocity bridge or controller server is launched; there is no actuator path.

The runtime node computes its fixed planar epoch transfer from estimated
poses only, after validating causal map/VIO support and an independently
observed held restart. Actual fresh corrected OpenVINS callbacks drive two
live TF edges `map -> shield_probe_odom -> shield_probe_base`, stamped with
source timestamps. These are private children: existing RTAB-Map `odom` /
`base_link` remain unchanged. The probe checks the composed TF against the
latest estimate, and checks current agreement with independent localization.
No cached VIO pose is republished as a new sensor timestamp.

The real Nav2 planner server is configured and activated using lifecycle
services. Its global costmap uses the saved-map localization occupancy grid
and the private robot TF frame. The probe chooses a nearby mapped free disk,
then submits two distinct real `ComputePathToPose` action requests for the
same map goal with implicit TF start. Both must succeed with nonempty paths,
a bounded endpoint error and fresh consistent TF; action UUIDs and evidence
are recorded. The original stationary gate is independently evaluated on
truth after the trial. A failed gate or planner fails the workflow.

The planner uses static and inflation layers only, not a local controller or
live obstacle avoidance. This is a stationary planner-only integration test,
not execution of navigation goals, cancellation of an active navigation
mission, or full in-mission recovery. It does not publish primary Nav2 odom,
modify the original mission, or release motion. All limits are provisional
engineering gates. The remaining integration must connect the recovery
contract to actual cancellation, exclusive primary TF/odom, active replanning
and a separately verified motion interlock.

## Independent planner integration gate

Because the probe cannot actuate the simulated robot and independently repeats
stationary localization and estimator restart, relevant planner changes now
also trigger its own push workflow. This permits testing the real Nav2 planner
in parallel with the moving recovery ablations, without treating motion
recovery as proven. Each successful action must return a finite map-frame
path, start within 0.25 m of the implicit live TF start, terminate within
0.25 m of the fixed goal and have length at least 0.10 m. Actual path coordinates
are exported as two CSV files and their lengths/start/end errors recorded.
This is not a full navigation mission or a collision-freedom certificate.

## First verified runtime result (2026-12-20)

[Run 50627131325](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/50627131325)
passed both live Nav2 action requests after a physical simulator estimator
process restart. Each path contained 21 poses, length 0.55939 m, start error
0.01590 m, and planned endpoint error 0 m. The private TF broadcaster emitted
30 fresh samples during the probe; independent stationary evaluation used 186
post-anchor pairs, with maximum truth position error 0.22623 m and yaw error
0.99154 degrees. The endpoint error describes the planned path, not physical
arrival. No motion was commanded.

The expanded workflow builds OpenVINS once, then independently launches near,
far and turned simulations (the same displaced spawns used in saved-map
relocalization). Each trial has a fresh database copy, isolated Gazebo
partition and separate process and path evidence. A failed trial does not
prevent the other trials from running. The summary requires all three runner
exit codes, source map/world hashes, both planner and independent handoff
verdicts, distinct action IDs, and path CSV counts and lengths. It fails on
missing or negative evidence and reports all scenario results. The extra poses
are exploratory replication in one scene, not a held-out benchmark. No
controller or velocity bridge is introduced.
