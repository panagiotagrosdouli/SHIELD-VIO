# Exploratory pilot results and warning metric reconciliation — 2026-12-12

The fixed reduced-signal pilot passed on PR #171, run [48947189148](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/48947189148), artifact 16604857057 SHA-256 `7279dcc6fbcd9d93e29f4cfe0e2a977384e0b4bae679cb3a4d6c9dea7282d2bf`. The initial seven-feature attempt failed on missing bias-change inputs; the six fully observed features were registered before the successful fitting run. No held-out test data loaded. Merged as 39baa0858de416980ed3546df91973fa393d4d16.

| Horizon (s) | Validation prevalence | Covariance AP | Reduced logistic AP | Covariance events detected / 15 | Reduced logistic events detected / 15 |
|---:|---:|---:|---:|---:|---:|
| 0.5 | 0.00706 | 0.22857 | 0.07938 | 4 | 0 |
| 1 | 0.01415 | 0.24430 | 0.10311 | 4 | 0 |
| 2 | 0.02841 | 0.23332 | 0.15246 | 5 | 0 |
| 3 | 0.04207 | 0.19253 | 0.15701 | 5 | 0 |
| 5 | 0.06922 | 0.16897 | 0.10618 | 5 | 0 |

At 2 s the covariance score AUROC=0.63177 vs reduced logistic=0.53667; covariance-only raw/Platt Brier=0.0276043/0.0275756, reduced raw/Platt Brier=0.6122235/0.0965313, calibration-prevalence reference=0.0276077. Calibration improves the reduced model relative to itself, not relative to the reference. Reduced logistic is worse than the covariance baseline in all five horizons; its selected diagnostic operating points detect no events. These are exploratory validation outcomes, no H1–H5 conclusion and no model selection. Only two validation physical sequences; all events degraded; visual/NIS signals unavailable.

## Warning metric discrepancy

The previous implementation counted unmatched duplicate crossings within a warning window as false alerts and used all eligible time in the denominator. The frozen failure-definition prose instead specifies crossings outside all warning windows and valid non-warning monitoring time. Preserve old reports and create a separately versioned scorer, with left-held eligibility interval integration and exact subtraction of the union of warning intervals. Crossings remain raw score crossings; a high score across a censoring boundary does not create an alert. Greedy one-to-one assignment in onset order prevents one crossing detecting multiple overlapping events; additional crossings inside any warning window are not false alerts. Report total and observable event recall plus timely detections at the 0.5 s reaction deadline. No-exposure rate is undefined and blocks search. Exact validation sweep over every distinct crossing state, no test access or refitting. Rescore fixed old operating points and separately report corrected validation-selected operating points. This is a candidate protocol reconciliation, not yet migration of all legacy confirmatory consumers.

## Next scientific blockers

Register and implement complete development coverage including MH_01_easy; audit source identity, actual covariance units and train/validation feature shift, add causal visual and innovation instrumentation to the OpenVINS integration, then predeclare additional development conditions and visual degradation evidence. Any subsequent model experiments after inspection of this validation pilot remain exploratory. TUM-VI inventory, V2/V3 confirmatory protocol reconciliation, internal ESKF accuracy, held-out tests and physical/closed-loop evidence are outstanding.
