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
