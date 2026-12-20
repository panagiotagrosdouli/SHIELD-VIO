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
