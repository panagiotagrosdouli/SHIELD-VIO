# Real Gazebo bootstrap recovery repeatability

The existing moving bootstrap configuration has produced successful
and unsuccessful runs, so a single green trial is insufficient. The new
repeatability workflow builds the exact same pinned OpenVINS source once,
then runs three freshly started Gazebo + ROS 2 Jazzy trials, named
repeat-1 through repeat-3. Each gets its own database copy, isolated Gazebo
partition, actual OpenVINS restart and unmodified bounded moving protocol,
live independent stop observer and conditional read-only Nav2 replanning.
No retry is substituted for a failed trial. Every runner exit is recorded.

The aggregate verifies source map/world, same near spawn, OpenVINS revision,
fresh and prior config hashes, bootstrap profile and actual separate process
receipts. All planned repetitions remain in the denominator, even if a report
is missing. Counts separately describe moving success, independent live stop
confirmation, and post-motion replan success. A green combined verdict
requires 3/3 complete successful repetitions with the same verified config.

This is exploratory repeatability within the same scene and appearance seed,
not a held-out robustness evaluation or deployment authorization. Same-seed
trials can still be correlated; a success fraction from three trials does not
establish reliability. No tolerance, speed, fault model or actuator policy
changes are made. The workflow launches three genuine simulator sessions,
not a replay or synthetic benchmark.

## Observed three-repetition result

[50636101239](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/50636101239)
verified the same map, world and bootstrap configuration across the three
independently restarted processes.

| Repeat | Truth displacement (m) | Maximum map/VIO disagreement (m) | Moving | Live stop | Replan |
|---|---:|---:|---|---|---|
| 1 | 0.40120 | 0.14662 | PASS | PASS | PASS |
| 2 | 0.40025 | 0.11059 | PASS | PASS | PASS |
| 3 | 0.31777 | 0.15704 | FAIL | PASS | Not run |

Overall 2/3 completed the moving-and-replan sequence, 3/3 confirmed the
independent live stop diagnostic. Repeat 3 remained an interlock stop
after 3.98 simulation seconds; its residual exceeded the 0.15 m gate.
The original workflow therefore failed as intended. No threshold change
is justified by these three same-configuration trials.
