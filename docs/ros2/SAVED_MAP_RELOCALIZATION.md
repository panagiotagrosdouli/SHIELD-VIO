# Saved-map relocalization pilot (exploratory)

The new independent stationary trial tests real Gazebo stereo images against the
previously saved RTAB-Map graph from clean baseline seed 1729, run 50597154343.
The map artifact expires; failure to download is a failed provenance gate, not
permission to substitute a different map. The original database is untouched.

The simulator starts at x=0.65 m rather than the mapping session's origin.
RTAB-Map uses independent stereo odometry and localization mode. It is not
provided the Gazebo spawn or ground-truth pose as an initial estimate. RTAB-Map may use its stored last localization as its internal prior; an actual new visual match is required by the evaluator. The
Gazebo ROS bridge has no actuator topics, and the trial is stationary.

The evaluator requires a visual loop to an existing saved graph node, at least
three distinct map-frame poses in the five seconds after the first observed
loop, at least one second of pose support, position error <=0.5 m and yaw
error <=20 degrees at every supported sample, and <=0.1 m measured displacement.
The map gauge is fixed using only the mapping session's first timestamped graph
node and independent mapping truth. Trial truth is used only after shutdown.
This is a planar engineering test, not a held-out evaluation or evidence that
OpenVINS recovered. It is not yet a live handoff to Nav2 and never releases
the divergence latch.

Next gates: run moving saved-map localization; prove false-match rejection
with a mismatched map; recover a fresh OpenVINS epoch, preserve continuous local
odometry and validate global map alignment; then integrate guarded Nav2
replanning. The original frozen predictor protocol, mission route and fault
schedule remain unchanged.
