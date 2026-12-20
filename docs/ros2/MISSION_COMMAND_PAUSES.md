# Matched mission: healthy command pauses versus real interlocks

The real Gazebo four-arm run [50634817190](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/50634817190)
started all four Nav2 missions. Three were cancelled on WAIT_COMMAND after
initial RUN; one reached its first goal and was cancelled on HOLD_RELOCALIZE
when visual features dropped to zero.

| Arm | Completed goals / 8 | Mission duration (sim s) | Cancellation state |
|---|---:|---:|---|
| clean baseline | 0 | 5.185 | WAIT_COMMAND |
| clean SHIELD | 1 | 10.136 | HOLD_RELOCALIZE |
| fault baseline | 0 | 9.616 | WAIT_COMMAND |
| fault SHIELD | 0 | 10.980 | WAIT_COMMAND |

The clean baseline command archive shows RUN, one WAIT_COMMAND at 5.160 s
relative to mission start, then RUN at 5.195 s. During WAIT_COMMAND,
the requested and applied velocities were zero, scan/sensor/map checks
were healthy, and the supervisor retained command authority. A transient
command gap is not by itself a localization failure. All four cancelled
actions produced exact-UUID cancellation acknowledgement and terminal status.

The goal orchestration now permits a bounded continuous healthy zero-command
pause (WAIT_COMMAND or RECOVERY_DWELL) after initial motion as well as at
startup. The budget is 10 wall seconds. Switching between zero states does
not extend the budget; a new RUN/SLOW observation ends the pause. Stale
supervisor reports, UNKNOWN, independent stop and actual localization or
divergence holds still cancel immediately. The supervisor policy, output
velocity limits, laser guard and actual health thresholds are unchanged.
Cancellation records freeze the triggering state before spinning for the
action result.

This is an orchestration change, not validation of physical stopping or
relocalization. The earlier run remains failed. The fault SHIELD arm
reported 7.533 s commanded motion above the 0.5 m ground-truth error
threshold, before scheduled faults were reached; no matched superiority or
safety claim is valid. Its sustained-speed guard did not latch. Nav2
collision-monitor shutdown also reported TF extrapolation and exit code
-11; attribution to shutdown rather than runtime requires further evidence.
