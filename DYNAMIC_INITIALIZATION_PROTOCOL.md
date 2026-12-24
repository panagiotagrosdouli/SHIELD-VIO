# Dynamic initialization development protocol

This is an experimental design, not an implemented initializer or a confirmatory result.

Use a bounded causal prefix of metric stereo relative poses and synchronized IMU samples. Anchor the first visual pose to remove translation and yaw gauge; do not use ground truth in initialization. Reject missing or disconnected visual edges rather than silently bridging them.

## Stage 1: rotational bias

For each edge, integrate bias-corrected body gyro samples over the exact edge interval. Minimize SO(3) log residuals between integrated and visual relative rotation using robust least squares. Record the singular values of the whitened bias Jacobian, residuals, support, and solver status. A constant bias is only a local window model. Extrinsic and timing errors can confound it.

## Stage 2: metric translation

Given the visual orientation and metric positions in the anchored frame, fit initial velocity, gravity vector and constant accelerometer bias using IMU position and velocity constraints. Enforce gravity magnitude 9.81 m/s². Test local observability on the gravity tangent space; do not accept a solution based only on low residual. Constant orientation can confound gravity and accelerometer bias.

## Acceptance

Reject nonfinite inputs, disconnected support, failed optimization, deficient scaled Jacobian rank, and implausible estimates. Thresholds must be declared using development data before evaluation. No ground-truth-based correction, no future samples, no retroactive output. Initialize at the end of the prefix with transported pose, velocity, bias and defensible covariance; otherwise report initialization failure.

## Validation

Synthetic known-bias trajectories with varying rotation and acceleration, stationary and degenerate cases, prefix invariance, frame convention checks and finite-difference Jacobians. Compare fixed-window stationary and dynamic initialization on common post-initialization timestamp support; report initialization success and latency separately. Keep default estimator unchanged until multi-sequence development validation. MH01 is exploratory only.
