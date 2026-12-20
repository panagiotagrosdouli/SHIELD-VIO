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
