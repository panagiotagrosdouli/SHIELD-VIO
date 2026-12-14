# ROS 2 Jazzy research robot interface

Target: TurtleBot 4, Gazebo Harmonic and eventually the physical robot. No physical robot connected or validated. This is a command-gate prototype, not a certified safety controller. Run only on an isolated ROS domain with simulator or disconnected drives. Default output /shield_vio/sim_cmd_vel deliberately does not command a base.

```bash
source /opt/ros/jazzy/setup.bash
export ROS_DOMAIN_ID=71
export PYTHONPATH="$PWD:$PYTHONPATH"
export ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST
/usr/bin/python3 -m shield_vio.ros2.robot_gate_node
# In another terminal with same environment:
/usr/bin/python3 -m scripts.ros2_gate_smoke
```

Input /shield_vio/cmd_vel_in uses TwistStamped; /shield_vio/health uses std_msgs/String containing exactly stamp_ns (ROS clock integer nanoseconds), risk, covariance_trace, visual_quality, imu_health. Only external health signals accepted; synthetic smoke health is not a VIO predictor. Inputs expire after 250 ms; steady clock watchdog ticks at 20 Hz. Source timestamps must strictly increase, be nonfuture and no older than 250 ms on receipt; source age consumes the same watchdog budget. Use wall-clock ROS timestamps for these isolated tests. Nonfinite, malformed, missing or stale input disarms. Explicit Trigger arm service requires fresh zero command and healthy state. Stop states latch disarm; no automatic recovery movement. Linear and angular caps 0.15 m/s and 0.5 rad/s before speed scaling. These are experimental limits, not established safe braking distances.

Official TurtleBot 4 simulator: https://turtlebot.github.io/turtlebot4-user-manual/software/turtlebot4_simulator.html . Install using vendor Jazzy instructions. Inspect namespaced controller topics and types before remapping; no automatic connection to robot. Next: simulator integration with Nav2 command routing and independent collision monitor; camera/IMU to estimator, measured real health; test emergency stop and base-level watchdog independently. Physical trials require lab supervision, physical emergency stop, independent base watchdog and obstacle protection, sole command authority and verified stopping distance. Process death/network loss cannot be made safe by this node alone. Do not connect real motors with this prototype.

## Gazebo lab wheel test

The self-contained SDF at assets/simulation/shield_lab_robot.sdf is a generic differential-drive research model, not an official TurtleBot 4 model. The Gazebo Harmonic CI test uses the real physics server and ros_gz_bridge, reports wheel odometry during normal, slow, stop, latched and watchdog phases, and never forwards to physical hardware. Synthetic health only; wheel odometry is not independent ground truth. No real camera, IMU, OpenVINS or Nav2 in this smoke. See workflow ros2-gazebo-lab.yml for exact isolated launch. References: https://gazebosim.org/docs/harmonic/ros2_integration/ and https://gazebosim.org/api/sim/8/classgz_1_1sim_1_1systems_1_1DiffDrive.html .
