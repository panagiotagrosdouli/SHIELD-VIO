# Moving handoff failure: exploratory ZUPT ablation

Original moving run 50624305472, artifact 17365344251, failed closed. The
actual command interval was 37.548–40.571 simulated seconds (3.023 s), after
which the controller commanded zero. Independent Gazebo truth displacement
was 0.24154 m. At the 40.4 s map observation the fixed transformed VIO disagreed
with the independent RTAB-Map estimate by 0.25895 m (the unchanged gate is
0.15 m). The fresh VIO barely translated. Therefore this is not a successful
moving recovery. The artifact has no individual interlock reason, but the
recorded estimate disagreement alone is sufficient to reject the gate.

Fresh OpenVINS logs repeatedly accepted zero-velocity updates at nonzero
visual disparities around 0.05–0.10 px (and up to 0.442 px), below the original
0.5 px threshold. The pinned upstream implementation enables disparity-based
acceptance and uses ZUPT availability to select stationary initialization.
Disabling ZUPT outright risks losing stationary initialization. Our new
exploratory variant changes only the fresh epoch disparity threshold from
0.5 to 0.02 px, retaining the original prior config and all interlocks,
command duration and independent offline truth evaluation. This stricter
value is a hypothesis derived from the failed pilot, not a calibrated or
confirmatory parameter. The original profile remains available as a runner
argument. The config byte hashes and profile are recorded separately.

The controller now records interlock diagnostics on abort, and evaluates the
interlock before reporting bounded completion. The evaluator preserves abort
displacement and map disagreement evidence without changing failure to pass.
The moving workflow triggers on relevant code pushes, so this ablation runs
without rerunning an older commit. The downstream replay and planner remain
success-gated. No original benchmark configuration or earlier result changed.
