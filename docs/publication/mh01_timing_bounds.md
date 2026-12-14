# MH01 timing feasibility follow-up (2026-12-14)

Run [49159736950](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/49159736950) completed both clean repeats and archived artifact 16695867220, ZIP SHA-256 cec30393f0cda389daa6369b8a19d179b1866dc5305c4901807ee29e80321c4b. The reconstructed 40 s cell and both repeats reported common-support ATE RMSE 0.0631847686 m and one-sample translational RPE RMSE 0.0150778285 m. Timing acceptance failed; do not extend the corpus.

The diagnostic recomputes both archived timing reports and derives exact inclusive integer-nanosecond bounds for a single hypothetical common shift of all eight episode onsets, keeping durations, severity, seed, horizons, eligibility and tail rules unchanged. A feasible intersection is necessary for clean timing support only; it is not permission to change the frozen design or an assertion about degraded outcomes. No candidate shift is selected. An empty interval is a valid negative result. Do not tune against degraded events or held-out data.

Next gates:
- Review the full bounds report and decide whether a separately versioned exploratory timing amendment is scientifically justified. Retain the original failed schedule and clean repeatability evidence.
- Review PR #182 causal history support audit before any model changes. Instrument visual/innovation diagnostics against a pinned OpenVINS revision and verify timestamps, units, missingness and noninterference with trajectory estimation.
- Reconcile V2/V3 and warning metric protocol; complete development coverage and visual degradation evidence. Train/calibrate only under explicitly registered development scope; freeze before test access.
- Complete TUM-VI source and held-out evaluation gates, paired baselines, grouped uncertainty, ablations, and estimator-error-coupled navigation utility. Report negative results and unresolved internal ESKF accuracy. Only then assess H1–H5 and prepare the manuscript.

No training, replay, test access, or corpus extension is authorized by this diagnostic.
