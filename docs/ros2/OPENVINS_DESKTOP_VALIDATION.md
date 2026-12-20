# Graphical OpenVINS navigation evidence

The [desktop workflow](../../.github/workflows/live-openvins-desktop.yml) builds the
same pinned upstream OpenVINS revision as the headless mission and starts the
actual Gazebo Harmonic GUI, RViz2 and SHIELD panel on an isolated virtual X11
display. It attempts a single 1 m Nav2 smoke goal with the odometry divergence
guard enabled and no scheduled fault. Ground truth is evaluated only after
shutdown. No synthetic health or replacement estimator is injected.

Artifacts include the actual X11 MP4, individual application screenshots,
Nav2 goal receipt, OpenVINS adapter provenance, estimated odometry, independent
Gazebo truth, supervisor commands, map and graph evidence. The offline gate
requires a completed goal, observed motion, at least 0.5 m independently observed
displacement, multiple graph nodes, continuous estimated and truth samples, pinned
OpenVINS and a valid recording. A failed gate leaves diagnostic artifacts; it
does not establish navigation success.

On Ubuntu 24.04 with the ROS Jazzy apt repository configured, an interactive
session can be started directly:

```bash
bash scripts/install_live_simulation.sh openvins "$HOME/shield_openvins_ws"
bash scripts/run_live_vio_mission.sh manual shield results/desktop-vio "$HOME/shield_openvins_ws" --interactive
```

This experiment does not establish recovery, full eight-waypoint completion,
loop closure or estimation accuracy. Those have separate gates.
