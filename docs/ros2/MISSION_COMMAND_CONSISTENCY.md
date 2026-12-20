# Timestamp-aligned command/odometry consistency (offline)

For each 1, 3 and 5 second window, integrate the recorded applied linear
and angular commands using piecewise-constant SE(2) unicycle kinematics.
Compare this motion with the relative OpenVINS-derived odom pose in its
initial local body frame. No trial truth is used to calculate the residual.
The independent Gazebo truth, corrected to the calibrated IMU origin,
scores both relative motion estimates at matching timestamps. The
calculation requires command coverage within 100 ms and nearest pose
associations within 100 ms (50 ms for the earlier odom endpoint).
Same-simulation-time command duplicates use the last published value.

| Run / arm | Mission complete | 5 s matched windows | Median command–odom residual (m) | Maximum command–odom residual (m) | Maximum command–truth vector error (m) |
|---|---|---:|---:|---:|---:|
| 50597154343 clean baseline | yes | 2029 | 0.054 | 0.582 | 0.093 |
| 50597154343 clean SHIELD | yes | 4432 | 0.029 | 0.535 | 0.093 |
| 50597154343 fault baseline | no | 361 | 1.369 | 20.727 | 0.062 |
| 50597154343 fault SHIELD | no | 918 | 1.456 | 15.670 | 0.064 |
| 50634817190 clean baseline | no | 4 | 0.371 | 0.373 | 0.003 |
| 50634817190 clean SHIELD | no | 103 | 0.225 | 0.401 | 0.008 |
| 50634817190 fault baseline | no | 93 | 0.182 | 0.332 | 0.015 |
| 50634817190 fault SHIELD | no | 119 | 0.484 | 1.091 | 0.014 |

Sources: [reference mission](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/50597154343)
and [cancelled mission](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/50634817190).
The latter fault SHIELD arm cancelled before the scheduled sensor injection,
yet showed a 5 s relative odom error of up to 1.091 m. Its corresponding
maximum command–truth error was 0.014 m (not necessarily the same window).

The residual could detect some underestimation or wrong-direction drift that
a sustained high-speed guard misses. However, the successful clean runs
also have large isolated residuals. A threshold or dwell rule cannot be
promoted based on these correlated single-seed samples.

This is timestamp-ordered offline evidence, not proof of causal callback
arrival order or actuator response. Commands are not independent measured
motion: slip, saturation, collision, delays and poor tracking may all cause
a residual. The evidence supports a simulator-only shadow monitor and
independent stereo/wheel validation, not active safety authorization.
No runtime guard, estimator setting, or original mission verdict is changed.

## Bounded-pause orchestrator run

[50636902531](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/50636902531)
completed zero of four eight-goal missions. The same offline scoring on
the actual stored data produced:

| Arm | Goals / 8 | 5 s matched windows | Median command–odom residual (m) | Maximum command–odom residual (m) | Maximum command–truth vector error (m) |
|---|---:|---:|---:|---:|---:|
| clean baseline | 2 | 502 | 0.151 | 0.399 | 0.086 |
| clean SHIELD | 0 | 101 | 0.061 | 0.125 | 0.011 |
| fault baseline | 6 | 4700 | 0.093 | 1.992 | 0.087 |
| fault SHIELD | 1 | 402 | 0.130 | 0.626 | 0.079 |

The SHIELD arms reported zero observed unsafe commanded-motion seconds
under the existing evaluator, while baseline clean/fault reported
13.933/180.555 seconds. Unequal goal completion and exposure prevent a
matched superiority or collision-safety claim. Both SHIELD arms cancelled
on HOLD_RELOCALIZE. The original mission verdict remains FAIL, despite
the improvement in some arm goal counts.
