# Live stereo/VIO consistency shadow

A second RTAB-Map stereo_odometry process consumes the same fault-relayed
stereo frames as OpenVINS. Its output topic and odom frame are private,
and TF publication is disabled. Neither observer publishes motion
commands or uses Gazebo truth. Shared cameras mean this is algorithmic
diversity, not independent sensing or independent failure modes.

The comparison requires stereo pose and OdomInfo at the same timestamp,
with tracking not lost and positive inliers, then associates a received
earlier-or-equal VIO sample within 50 ms. Missing support, reported lost
tracking and discontinuities over 250 ms restart the window history.
Pending data and recent VIO arrivals have a 0.5 s wall-time age limit.
The observer compares local relative displacement over 1, 3 and 5 second
windows and archives both pose timestamp pairs and actual arrival time.
Unreported tracking failures or common-mode errors are not ruled out.
No threshold is used to authorize or prohibit motion.

The separate CI workflow runs the original fault SHIELD mission with both
command and stereo observers. Its diagnostic verdict requires at least
three supported windows fully within the mission with nontrivial stereo
translation. It preserves the original mission completion status
separately, along with raw diagnostics and Gazebo truth for offline scoring.
A passing diagnostic does not establish accuracy, safe navigation or fault
recovery. The additional stereo processing can perturb scheduling; compare
with the prior runs only as exploratory evidence.
