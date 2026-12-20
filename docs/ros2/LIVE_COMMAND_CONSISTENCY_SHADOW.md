# Live read-only command consistency shadow

The observer subscribes to the actual supervisor telemetry and the OpenVINS
adapter's odom stream on ROS 2. It creates no velocity publisher, TF
publisher, action client or motion-permission output and never reads
Gazebo truth. It is not part of the supervisor policy.

For each received odometry sample it evaluates 1, 3 and 5 second relative
body-frame displacement windows against the piecewise-constant applied
command integral. Only callbacks already received can contribute;
historical odometry anchors are earlier-or-equal to the nominal window
start. The trace records arrival wall time and actual interval duration.
Duplicate odometry is rejected; duplicate command stamps replace the
held value. A backward command clock resets history. Command gaps over
100 ms and command callback age over 0.5 wall seconds are unsupported.
History is bounded. The report counts missing evidence instead of
substituting zero residuals.

The separate `live-command-consistency-shadow` workflow launches the original
fault SHIELD mission in an isolated CI job, waits for its supervisor to
appear, and attaches the observer to the private ROS domain. It archives
the original mission result separately from the diagnostic result. Only
supported windows wholly within the mission with nontrivial integrated
translation count toward the diagnostic verdict. This checks live data
flow, not estimator accuracy or fault-recovery success; a failed mission
is never relabeled a successful mission.

No threshold or motion authority is introduced. Command integration is
not an independent measurement of physical displacement. A future study
must compare the shadow residual with independent stereo/wheel motion,
test timing and false holds over more seeds, and validate on held-out
scenes before considering any active safety policy.

## Actual live result and held-out truth scoring

[Run 50637829127](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/50637829127)
passed the diagnostic, with 670 command callbacks, 329 odometry callbacks,
and 432 nontrivial command windows wholly within the actual mission.
The original fault SHIELD mission remained incomplete (0/8 goals).

The offline assessor scores the *recorded* arrival-ordered vectors rather
than reconstructing a more favorable offline observer. All 432 moving
windows had associated Gazebo truth, with no change to the live residual.

| Window (s) | Count | Median shadow residual (m) | Median odom–truth error (m) | Max difference (m) |
|---|---:|---:|---:|---:|
| 1 | 176 | 0.05624 | 0.05648 | 0.00226 |
| 3 | 148 | 0.10216 | 0.10153 | 0.00471 |
| 5 | 108 | 0.17829 | 0.18129 | 0.01128 |

The 5 s maximum residual was 0.37552 m and maximum independent odom
vector error 0.37504 m. These are maxima, not necessarily coincident.
The median absolute difference between residual and true vector error
was 0.00184 m over the 5 s moving windows.

The first recorded HOLD_RELOCALIZE was at simulation time 15.209 s
(10.359 s after start). The heuristic score was 0.8, visual feature count
12, other recorded health booleans true, and applied velocity zero.
The preceding same-host wall-arrival-filtered 5 s windows numbered 107,
with maximum residual 0.37552 m. The final eligible 5 s record
arrived 0.00979 wall seconds before the hold, with residual 0.18653 m.
A later-arriving sample with an earlier simulation stamp is explicitly
excluded from the pre-hold count. The cancellation retained exact UUID
and terminal acknowledgement; the scheduled sensor injection had not
yet occurred. This is correlated single-run simulator evidence, not a
validated advance warning for faults, actuator acknowledgement, or
evidence of successful recovery. The scoring workflow does not modify
the observer or mission.
