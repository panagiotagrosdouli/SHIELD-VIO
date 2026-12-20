# Stationary saved-map process replacement

The three actual repeatability runs in 50636101239 contained zero new
visual loop-closure IDs after the independent stop confirmation window.
Repeated map poses alone cannot establish new localization. This pilot
therefore tests a fresh RTAB-Map process in the same still-running Gazebo
simulation, after either completed motion or a bounded interlock stop.

The explicit --relocalize mode requires the independent live stop
receipt, ends original pose recorders and the old SLAM process group,
checks process termination and ROS discovery, then starts a new
localization process from a hash-verified untouched source map copy.
The new recorder runs in its own output directory. Gazebo, the stereo
bridge and the fresh OpenVINS process remain in place. No motion node
or planner is restarted and no truth is supplied to either estimator.

Offline scoring requires new known-map visual loop closure, the
existing saved-map position/yaw accuracy gate in the original mapping
gauge, and continued stationarity (up to 0.1 m truth displacement) with
continuous evaluation-only truth coverage from stop to the last new
map pose. Old and new epochs cannot be mixed. A successful diagnostic
does not overwrite a failed original moving verdict; actuator control
is never re-enabled. It also does not yet establish a continuous
map/odom transform handoff or safe autonomous navigation after restart.

The runtime path passed the actual Gazebo trial described below. Its unit
tests exercise the scoring gate and fail closed on missing process
receipts, old poses, absent loop events and motion after stop.

## Candidate transfer without changing odom

The follow-up offline workflow starts only after a successful stationary
reacquisition diagnostic (or explicit dispatch with an archived run).
It reproduces the original pre-motion alignment and stationary seam,
requires a new known-map loop after stop, forms a single new map-from-VIO
candidate, and checks at least three later map timestamps against the
unchanged 0.15 m / 10 degree residual gate. VIO timestamps must remain
continuous through the map restart. The previous odom-from-VIO transform
is retained exactly; only the proposed map-from-odom transform changes.

The transfer candidate uses no truth and is never published. It is an
offline prerequisite, not a simulator motion authorization or a completed
Nav2 replan. The real process-replacement and candidate-transfer evidence are documented below.

## Verified simulator evidence (2026-12-20)

- [Stationary reacquisition run 50666915824](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/50666915824): the initial bounded motion stopped on the existing 0.15 m fixed-transform disagreement limit (observed 0.171 m); it did not complete. After confirmed stop, the replacement RTAB-Map process produced one new known-map visual loop and six associated poses, maximum map position error 0.368 m and yaw error 3.938 degrees. Independent truth measured a maximum displacement of 0.002147 m during the reacquisition trial. The stationary diagnostic passed.
- [Offline transfer candidate run 50668368796](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/50668368796): 54 supporting pose pairs, maximum residual 0.03205 m and 0.489 degrees. The proposed map-from-odom changed by 0.616 m and 5.520 degrees, while odom-from-VIO was unchanged. No truth was used by the transfer gate.

Neither run published the candidate to an active navigation transform, authorized new motion, or completed the original mission. The next runtime gate must verify TF ownership and actual replanning after the candidate transfer before any further closed-loop motion test.
