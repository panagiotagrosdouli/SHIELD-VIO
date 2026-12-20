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

## Live stop observer in the bounded simulation

The opt-in post-motion replan runner now keeps the same isolated command
publisher alive after a bounded completion or interlock stop. It sends zeros
and reads their ROS topic echoes; it also subscribes to the independent
RTAB-Map stereo odometry and requires finite pose covariance, a fresh advancing
clock, two seconds of consistent publisher ownership, continuous fresh
zero-command echoes and the original two-second stereo stability criterion.
A nonzero echo or invalid/nonmonotonic stereo observation latches rejection.
Only completed bounded motion with an affirmative live stop report can proceed
to the read-only Nav2 planner. The combined offline outcome additionally
requires the corresponding stop report. A denied stop leaves all motion
disabled and no planner is started. The original non-replan runner remains
available. No ground truth is supplied to the live observer.

This proves only estimated stationarity and transport-level zero-command
evidence in the simulator, not motor acknowledgement or a certified physical
stop. The provisional covariance limits and live timing must still be verified
against the actual ROS runtime; the monitor never releases motion.

### Observed live stop result

Run [50633827816](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/50633827816)
confirmed the live stop observer: 39 stereo poses, 47 fresh zero-command
echoes, maximum position range 0.000549 m and yaw range 0.00457 degrees.
The same moving experiment failed at the existing map/VIO interlock
(0.309985 m disagreement versus the 0.15 m limit). No Nav2 planner was
started. This is a successful live stop after an unsuccessful motion
trial, not a fully successful recovery. The combined evaluator now
preserves the motion failure and independent stop result even when a
planner report is intentionally absent.
