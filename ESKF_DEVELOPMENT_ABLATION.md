# ESKF development ablation protocol

Status: exploratory development only. No sealed test data or model selection authorization.

Use one checksum-verified MH_01_easy acquisition, one conversion, identical CLI flags (--stereo-pnp), calibration, initialization, alignment, evaluation support and dependency versions. Record exact revisions and dependency manifests. Report failures and missing outputs rather than silently dropping runs.

## Cumulative checkpoints

| ID | Revision | Change since previous checkpoint |
|---|---|---|
| A0 | d967b2a10fa4af78c7b875f53f4b4ea1f3f39b65 | Original baseline |
| A1 | 45dad665c85e3d4011d1f232a55f412164a39d6d | Numerical solves, rotation logarithm and covariance reset |
| A2 | e9d8e6db284643dcb67f7daad7f581b22619a764 | Preintegration and stateful ESKF discretization |
| A3 | eab7d956290ba0b21f2eb6f28a849872edca571c | Stereo geometry, PnP and extrinsic validation |
| A4 | 3f4b9f29beb2cd66b9765580427aa82381945c3f | Camera boundary propagation |

These are cumulative checkpoints, not independent factorial interventions. Verify which implementation and code paths the replay actually exercises before attributing any effect. In particular A2 may not exercise the modified stateful ESKF or preintegrator in the stereo backend. A null effect does not establish equivalence.

Report ATE RMSE, translational and rotational RPE with identical evaluation intervals, trajectory coverage, accepted/rejected visual updates and numerical failures where available. Record runtime separately. Compare matched support and disclose any coverage difference. Do not select the best revision from this single sequence as a confirmatory result.

The initial A0 versus full candidate run is a development smoke comparison. Later ablations require a shared dependency lock and identical dataset identity. No performance or safety improvement is asserted until measurements exist.

## Replay implementation audit

The default --stereo-pnp CLI selects ESKFBackend (unless an experimental backend flag is supplied). ESKFBackend imports ErrorStateEKF from shield_vio.estimation.eskf, not shield_vio.estimation.error_state_ekf. Consequently A2 is not a valid isolated test of the stateful ESKF discretization or preintegration corrections. Evaluate those separately using their numerical regression tests and dedicated runner; do not interpret a null A2 result as evidence against those corrections. For the default stereo replay prioritize A0, A1, A3 and A4. Keep the A2 checkpoint recorded for reproducibility.
