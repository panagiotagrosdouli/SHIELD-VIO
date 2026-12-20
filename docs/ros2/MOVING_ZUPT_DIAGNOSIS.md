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

## Bootstrap-only alternative

The next independent variant keeps the original 0.5 px disparity threshold
but explicitly terminates ZUPT after one simulated second from successful
initialization in the fresh process. The opt-in patch is applied on the
pinned, already Jazzy-patched OpenVINS source only for the moving workflow;
only the fresh process receives `SHIELD_ZUPT_BOOTSTRAP_ONLY=1`. The previous
process and frozen benchmarks retain their original semantics. All three
upstream ZUPT update/feed gates honor the latched closed state. The genuine
camera branch emits a single timestamped marker and returns to normal MSCKF
propagation and feature updates; no pose, truth or synthetic measurement is
injected. The bounded motion supervisor waits for that marker and at least
three seconds with three distinct independent map/VIO pairs after closure,
in addition to the original agreement and freshness interlocks. Offline
scoring verifies the marker and the causal sample support. The strict
threshold and original variants remain selectable workflow inputs.

This is a causal engineering alternative, not a proven fix until simulator
runtime and independent truth evaluation pass. In particular, normal feature
updates may still drift or fail in low-texture scenes. A missed marker or
insufficient post-cutoff support denies motion rather than relaxing the gate.

## Explicit causal gate rejection

The fixed-transform gate now indexes the already-validated VIO timestamps once
per evaluation; it preserves the original 100 ms association tolerance, anchor,
support and disagreement thresholds. The runtime interlock records the exact
gate reason, maximum residual and first rejected map/VIO pair rather than only
a boolean. Replaying all three archived trials up to their recorded start/stop
timestamps reproduced a passing pre-motion gate and a fixed-transform
disagreement at stop (0.259, 0.176, 0.261 m respectively). This is an offline
verification, not a new successful motion trial. Automatic and manual moving
workflow defaults now both select the experimental bootstrap-only profile;
all three profiles remain selectable.
