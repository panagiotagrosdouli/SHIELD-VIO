# Bounded moving fresh OpenVINS handoff pilot

The separate simulator-only experiment runs automatically after a successful
stationary handoff workflow (or can be dispatched manually). It repeats the
actual stop/relaunch of pinned OpenVINS while independent RTAB-Map continues
saved-map localization. The original frozen benchmark and its results are
unchanged.

The motion module sees only estimated map/VIO evidence, simulation clock and
LiDAR, never simulator pose truth. The initial fixed SE(2) transform requires a
known saved-map visual loop before the fresh epoch, distinct corrected samples
from non-overlapping epochs and at least three consistent later RTAB-Map/VIO
pairs. No command is issued on missing, stale or inconsistent evidence. When
this gate and forward LiDAR clearance succeed, a bounded 5 simulated-second
0.08 m/s forward command is issued to the isolated Gazebo bridge. The command
is latched off after timeout or any interlock failure; zero commands are sent
on exit. A paused or stalled clock does not extend the wall-time limit.

Offline evaluation replays the causal gate, checks the stationary prefix using
independent truth and verifies the command trace, 0.25–0.55 m of actual
translation and moving-pose coverage. The fixed transform is never refitted
on moving samples. Provisional tolerances: 0.15 m/10 deg against the independent
localizer, 0.5 m/20 deg against simulation truth. Reports and raw logs are
uploaded even when the experiment refuses motion or fails.

This is NOT a Nav2 mission restart, a real-world actuator controller, a safety
certificate, a fault-injection recovery or proof of general navigation. The
forward LiDAR test and numerical limits are pilot-specific engineering gates,
not calibrated risk bounds. The next experiment must demonstrate continuous
odometry and fail-closed in-mission recovery with replanning.

## First successful bootstrap moving recovery and next integration gate

Run [50628567567](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/50628567567)
passed the unchanged bounded-motion evaluator: 0.39865 m truth displacement,
six moving map/VIO pairs, maximum map disagreement 0.13266 m (limit 0.15 m),
maximum aligned truth error 0.27203 m and yaw error 2.079 degrees.
The earlier strict repeat 50627550483 failed at 0.18073 m disagreement.
This is one successful exploratory bootstrap trial, not a robustness or
deployment claim. The three stationary scenarios in run 50628869103 also
passed with six actual Nav2 paths, independently of the moving run.

The next workflow enables an optional post-motion planner probe in the same
Gazebo session. The bounded motion supervisor must first finish and log zero
velocity. The probe reproduces the pre-motion alignment from the causal prefix
and requires fresh independent map/VIO agreement after the stop, without
resetting the estimator or changing its frozen transform. It then uses the
existing private TF chain and real Nav2 planner server to request two distinct
paths from the current pose. No new velocity commands are issued; offline truth
checks the robot remains stopped during planning. The overall run requires
both the unchanged motion gate and post-motion replan gate. This is still not
closed-loop execution of a Nav2 path or recovery during an active Nav2 goal.
