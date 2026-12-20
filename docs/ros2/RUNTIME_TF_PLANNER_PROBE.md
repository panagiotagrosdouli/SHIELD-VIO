# Live recovery TF + Nav2 planner probe

This separate ROS 2 Jazzy / Gazebo experiment is chained after a successful
continuous epoch replay, or can be dispatched manually. It repeats actual
OpenVINS stop/relaunch and independent RTAB-Map saved-map localization. No
velocity bridge or controller server is launched; there is no actuator path.

The runtime node computes its fixed planar epoch transfer from estimated
poses only, after validating causal map/VIO support and an independently
observed held restart. Actual fresh corrected OpenVINS callbacks drive two
live TF edges `map -> shield_probe_odom -> shield_probe_base`, stamped with
source timestamps. These are private children: existing RTAB-Map `odom` /
`base_link` remain unchanged. The probe checks the composed TF against the
latest estimate, and checks current agreement with independent localization.
No cached VIO pose is republished as a new sensor timestamp.

The real Nav2 planner server is configured and activated using lifecycle
services. Its global costmap uses the saved-map localization occupancy grid
and the private robot TF frame. The probe chooses a nearby mapped free disk,
then submits two distinct real `ComputePathToPose` action requests for the
same map goal with implicit TF start. Both must succeed with nonempty paths,
a bounded endpoint error and fresh consistent TF; action UUIDs and evidence
are recorded. The original stationary gate is independently evaluated on
truth after the trial. A failed gate or planner fails the workflow.

The planner uses static and inflation layers only, not a local controller or
live obstacle avoidance. This is a stationary planner-only integration test,
not execution of navigation goals, cancellation of an active navigation
mission, or full in-mission recovery. It does not publish primary Nav2 odom,
modify the original mission, or release motion. All limits are provisional
engineering gates. The remaining integration must connect the recovery
contract to actual cancellation, exclusive primary TF/odom, active replanning
and a separately verified motion interlock.
