# Real Nav2 controller probe with no actuator authority

The successful stationary recovery pipeline is extended for the near case only
with an actual controller_server and FollowPath action. The prior estimator
is stopped, restarted, and aligned exactly as in the stationary planner probe.
The real Nav2 planner produces the path; the controller receives live private
TF and planar odometry under /shield_probe/odom (actual body twist, deliberately
uninformative pose covariance). It uses the static saved-map and inflation
costmap with private frames, not a local obstacle-avoidance certification.

The controller's cmd_vel is remapped to /shield_probe/cmd_vel, with the probe
as its only subscriber. There is no Gazebo actuator bridge; the probe checks
the private command ownership and absence of publishers/subscribers on the
simulator actuator topic. Three bounded finite nonzero commands from the real
active action are required before cancelling the exact UUID and observing its
terminal CANCELED result. The private command channel must subsequently stay
quiet or zero for one wall second with fresh TF. The result and command trace
are recorded in controller_probe_report.json. The stationary offline truth
gate still must pass. Far and turned retain planner-only tests.

This deliberate dry run does not drive the robot, prove successful path
tracking, or test recovery from a moving active Nav2 goal. It checks the
controller/action integration without enabling the actuator path. The
new runtime configuration and provisional command bounds must be verified
against the actual Jazzy run; unit tests do not establish runtime success.
