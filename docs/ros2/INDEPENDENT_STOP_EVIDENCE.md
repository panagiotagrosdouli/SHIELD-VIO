# Independent estimated stop evidence (exploratory, offline)

The moving recovery and failed strict-repeat artifacts contain an independent
RTAB-Map stereo odometry stream in odom/base_link and the bounded supervisor's
zero-command event. A causal estimate uses only those records in the first
two simulated seconds after stop. It rejects missing zero commands, additional
nonzero commands, wrong frame, stale, duplicate or sparse observations, and
requires all pairwise planar position/yaw differences <=0.03 m / 2 degrees.
These are provisional engineering values, not calibrated safety limits.

| Actual Gazebo run | Motion result | Stereo samples | Max stereo position range (m) | Max stereo yaw range (deg) | Max truth position range (m) |
|---|---|---:|---:|---:|---:|
| [50628567567](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/50628567567) bootstrap | completed | 40 | 0.006980 | 0.04525 | 0.00003134 |
| [50627550483](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/50627550483) strict | interlock stop | 40 | 0.017323 | 0.11784 | 0.00003134 |

Both historical stop windows satisfy the exploratory estimated-stop criterion.
The strict moving recovery remains a failed trial. Ground truth was used only
after the estimated decision; it contains 100 samples per interval. This is
not proof that a live action has been cancelled, a stationary odometry stream
cannot be falsely confident, or an actuator is disabled. The historical CSV
does not contain continued applied-command watchdog messages or full stereo
tracking-quality evidence. A live adapter still needs continuously fresh zero
applied commands, validated stereo tracking quality and publisher ownership,
monotonic ROS and wall clocks, and an independent physical safety mechanism.
The new diagnostic workflow reproduces these measurements from pinned artifacts,
without enabling any motion.
