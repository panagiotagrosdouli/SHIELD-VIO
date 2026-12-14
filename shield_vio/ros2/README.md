# ROS 2 Jazzy research robot interface

Target: TurtleBot 4, Gazebo Harmonic and eventually the physical robot. No physical robot connected or validated. This is a command-gate prototype, not a certified safety controller. Run only on an isolated ROS domain with simulator or disconnected drives. Default output /shield_vio/sim_cmd_vel deliberately does not command a base.

```bash
source /opt/ros/jazzy/setup.bash
export ROS_DOMAIN_ID=71
export PYTHONPATH="$PWD"
python3 -m shield_vio.ros2.robot_gate_node
# In another terminal with same environment:
python3 -m scripts.ros2_gate_smoke
```

Input /shield_vio/cmd_vel_in uses TwistStamped; /shield_vio/health uses std_msgs/String containing exactly stamp_ns (ROS clock integer nanoseconds), risk, covariance_trace, visual_quality, imu_health. Only external health signals accepted; synthetic smoke health is not a VIO predictor. Inputs expire after 250 ms; steady clock watchdog ticks at 20 Hz. Source timestamps must be nonfuture and no older than 250 ms on receipt. Nonfinite, malformed, missing or stale input disarms. Explicit Trigger arm service requires fresh zero command and healthy state. Stop states latch disarm; no automatic recovery movement. Linear and angular caps 0.15 m/s and 0.5 rad/s before speed scaling. These are experimental limits, not established safe braking distances.

Official TurtleBot 4 simulator: https://turtlebot.github.io/turtlebot4-user-manual/software/turtlebot4_simulator.html . Install using vendor Jazzy instructions. Inspect namespaced controller topics and types before remapping; no automatic connection to robot. Next: simulator integration with Nav2 command routing and independent collision monitor; camera/IMU to estimator, measured real health; test emergency stop and base-level watchdog independently. Physical trials require lab supervision, physical emergency stop, independent base watchdog and obstacle protection, sole command authority and verified stopping distance. Process death/network loss cannot be made safe by this node alone. Do not connect real motors with this prototype.
