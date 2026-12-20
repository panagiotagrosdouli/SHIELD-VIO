# Archived moving recovery comparison

Three actual Gazebo trials use the same source map hash, world hash, near spawn
and independent RTAB-Map stereo frontend. The source map and fresh config hashes
are checked by the offline comparison; truth is used only for evaluation.

| Pilot run | Motion (s) | Truth (m) | VIO (m) | VIO/truth | Max map–VIO (m) | Matched pairs | Gate |
|---|---:|---:|---:|---:|---:|---:|---|
| [Original](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/50624305472) | 3.023 | 0.242 | 0.003 | 0.014 | 0.259 | 3 | FAIL |
| [Strict disparity](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/50625894559) | 2.002 | 0.159 | 0.165 | 1.038 | 0.176 | 2 | FAIL |
| [Bootstrap only](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/50626517760) | 4.996 | 0.399 | 0.420 | 1.052 | 0.261 | 5 | FAIL |

Max position error relative to the original mapping truth anchor, at matched
map observations: original map/VIO 0.299/0.391 m; strict 0.362/0.201 m;
bootstrap 0.358/0.247 m. Accepted ZUPT log messages over the entire fresh
estimator log: 2181, 73, 0 respectively (not normalized rates).
Bootstrap closure marker: 32.750 s simulation time.

The original trial shows very low displacement response. Both alternatives
show near-unity displacement magnitude ratios, but direction and absolute
pose accuracy are not established by that ratio. All three stopped at the
interlock; none met the existing 0.15 m map–VIO disagreement criterion.
Different abort times and sparse paired samples preclude equal-horizon
comparison or causal claims. There is one pilot per profile; no statistical
generalization or authorization to deploy is implied.

Run the **Archived moving recovery profile comparison** workflow for the
JSON, CSV and three-panel figure. It reads pinned historical artifacts
while retained by GitHub; if any expire, it fails rather than substituting
synthetic or unrelated data. Workflow success means analysis ran, not
that a motion trial passed.
