# Post-hoc audit of live mission seed 1729

Run 50006561204 failed its matched mission gate. Downloaded artifact 17096008914 and independently verified ZIP SHA-256 539ddcdbad1463277249b2fedafc09c70ac6b4ef64d954c887c8651a24a1e0b8. All four preflight receipts passed and all six required Nav2 lifecycle states were active at mission start. Both fault deliveries verified. No complete mission. The fault SHIELD hold/resume was observed, not proof of global relocalization.

Independently recomputed position errors from CSV with initial rigid orientation/translation alignment, the existing truth lever arm [0,0,0.12] m, nearest pose association within 100 ms, and unique command timestamps. The first 30 and 54 s after each arm's mission start are post-hoc common elapsed windows, not matched task completion or a causal treatment comparison. Exclude command gaps above 0.25 s and missing pose associations. Time-weighted RMSE is a new descriptive diagnostic, not the existing sample-weighted primary output.

| Arm | First sample error >0.5 m (s) | 54s supported (s) | 54s time-weighted RMSE (m) | 54s vertical RMSE (m) | 54s unsafe command (s) | 54s unsafe command with score <0.4 (s) |
|---|---:|---:|---:|---:|---:|---:|
| clean baseline | 11.853 | 53.998 | 12.119 | 0.652 | 27.670 | 25.286 |
| clean shield | 4.488 | 54.000 | 0.884 | 0.053 | 35.888 | 35.888 |
| fault baseline | 13.693 | 53.969 | 3.246 | 0.106 | 23.711 | 20.043 |
| fault shield | 5.545 | 54.000 | 1.666 | 0.144 | 38.343 | 38.343 |

These numbers were independently computed locally using pandas/scipy on the downloaded ZIP; a dependency-light reusable audit using the existing evaluation helpers is added here, with regression cases. Its exact reproduction must be checked in CI. The clean baseline shows substantial primarily horizontal divergence and failed planning; planner failures also appear in the other arms. All four logs show collision_monitor exit -11 during shutdown; no evidence here that the shutdown crash caused mission failure. The heuristic under-reports hazardous localization error in these data. The fault shield's shorter entire mission duration must not be used to claim lower exposure. No collision, physical safety, H5 acceptance, or model selection claim.

Next: compare independent stereo odometry and fused VIO on the same recorded inputs, diagnose yaw/frame consistency and motion-conditioned health, then evaluate an explicitly registered candidate on new development seeds with matched tasks. Do not tune a risk threshold against these four repeatedly inspected arms or use evaluation truth for control.
