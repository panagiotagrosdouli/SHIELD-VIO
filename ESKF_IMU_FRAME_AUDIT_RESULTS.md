# MH01 offline IMU frame audit

Development-only diagnostic, GitHub Actions run 51413236425, job 158862621561, revision 974d83fa08457e9919568ba9a36ecdc48ac1fcd8. Shared checksum-verified portable EuRoC acquisition.

- Associated IMU samples: 36385.
- Initial reference body-down tilt from identity: 65.42022202514586 degrees.
- Median raw acceleration norm: 9.797857529367274 m/s².
- Best tested acceleration convention: non-transposed orientation, additive negative-z gravity, uncorrected force; componentwise RMSE 0.7150272793999783 m/s².
- Direct body angular-rate componentwise RMSE: 0.05241077778467228 rad/s; reversed rate: 0.28813367497879944 rad/s.
- After offline constant residual mean removal: 0.023315785458351394 rad/s.

These findings support the existing rotation/gravity convention on this sequence, and motivate investigating causal initialization and gyro bias observability. The pose-only reference has no independent bias labels; the acceleration reference is differentiated smoothed position. The fitted residual mean is not a deployable bias estimate and must never initialize or tune the estimator using ground truth. Initial tilt is relative to the reference world frame, not proof of the complete drift mechanism. The earlier stationary initialization rejected the first 100 samples; do not relax that gate post hoc. Next evaluate causal visual-inertial initialization with explicit readiness, common evaluation support and independently validated bias estimates. Visual-only results remain pending. No confirmatory or safety claims.
