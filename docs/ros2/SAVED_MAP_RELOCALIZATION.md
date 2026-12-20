# Saved-map relocalization pilot (exploratory)

The new independent stationary trial tests real Gazebo stereo images against the
previously saved RTAB-Map graph from clean baseline seed 1729, run 50597154343.
The map artifact expires; failure to download is a failed provenance gate, not
permission to substitute a different map. The original database is untouched.

The first simulator trial starts at x=0.65 m rather than the mapping session's origin.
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

## Observed first pilot (2026-12-20)

[Run 50617781931](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/50617781931) passed: first visual loop at 2.1 s simulator time; five associated poses; maximum planar position error 0.1812 m; maximum yaw error 0.6379 degrees; motion remained effectively zero. This single stationary trial is not a recovery or superiority claim.

## Expanded stationary replication

The next workflow runs three independently started sessions against the same immutable clean mapping artifact: near (0.65, 0, 0), far (1.1, 0, 0), and turned (0.8, 0.35, pi/2), in meters and radians. Each uses its own database copy and unchanged evaluation gate. Every failed scenario remains evidence; no tuning or cherry-picking. These are exploratory poses in the same scene, not independent experimental seeds. The spawn is not sent to the localization node.

Next gates: run moving saved-map localization; prove false-match rejection
with a mismatched map; recover a fresh OpenVINS epoch, preserve continuous local
odometry and validate global map alignment; then integrate guarded Nav2
replanning. The original frozen predictor protocol, mission route and fault
schedule remain unchanged.

## Concurrent live OpenVINS mission result

[Run 50617070722](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/50617070722) failed its matched completion gate: clean baseline 1/8, clean SHIELD 8/8, fault baseline 5/8, fault SHIELD 0/8. Both fault deliveries were observed. Fault SHIELD latched at 32.896 s after mission start and recorded 195.919 s total held duration. Its raw odometry RMSE remained 3.226 m; the latch is not a relocalization mechanism. The clean SHIELD arm also accumulated 74.963 s of commanded motion above the 0.5 m error threshold without a divergence latch, demonstrating that slow drift is not covered by the current speed-consistency heuristic. Paired superiority is not established.
