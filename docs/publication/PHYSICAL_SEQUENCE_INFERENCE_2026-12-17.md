# Physical-sequence inference and expanded TUM-VI acquisition

The legacy paired run bootstrap resamples complete condition/seed runs, not frames, but repeated runs from one physical trajectory can remain correlated. Add a separate exploratory physical-parent bootstrap: strict pairing and finite metric checks, equal weighting of physical parents, average scalar run metrics within parent, resample parent means. This is a macro estimand, not pooled AP, and unbalanced condition coverage needs separate review. Suppress intervals with fewer than five parents by default as a reporting guard only; five is not evidence of sufficient power. Dataset/scene-level clustering or hierarchical analysis is still needed for claims spanning environments. No change to frozen confirmatory protocol.

## Actual data status
TUM-VI room1 metadata run 50014064259 and room2–4 matrix 50014064261 passed. Four archives had verified published MD5 and pinned OpenVINS calibration; 10,752 exact stereo pairs, 107,190 IMU and 60,293 mocap samples across approximately 537.4 s camera span. MoCap gaps >3x median: 26/49/76/31, maximum 1.058333/2.491667/1.991666/0.483334 s. These are timestamp/index checks, not complete pose validation or estimator replay. Room5/6 remain unopened.

## Existing fixed-tree pilot: physical-sequence descriptive contrast
The already downloaded fixed-tree artifact 17094609840, SHA-256 f9d59f43a907ef65c09465ff02dfae87ec446a75d8c7bfb1f9e2f100261b858f, reports only two distinct validation parents. At 2 s, sequence-specific AP:

| Physical parent | Covariance | Logistic Platt | GBT Platt |
|---|---:|---:|---:|
| V2_01_easy | 0.318443 | 0.258685 | 0.053082 |
| V2_02_medium | 0.152120 | 0.069664 | 0.096682 |
| Equal-parent mean | 0.235282 | 0.164175 | 0.074882 |

Values read from report by_sequence, not an independent prediction recomputation. Covariance exceeds both candidates on both parents at 2 s; at 5 s the second parent instead has higher GBT AP (0.164247 vs 0.115631 covariance). Do not infer universal superiority from two validation parents. No confidence interval or hypothesis acceptance; no model selection, fitting or held-out access. The new scalar bootstrap helper is not used to calculate pooled sequence AP and has not yet been integrated into the confirmatory pipeline.
