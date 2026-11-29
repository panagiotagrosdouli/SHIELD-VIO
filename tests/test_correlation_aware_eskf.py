from __future__ import annotations

import numpy as np
import pytest

from shield_vio.backends.correlation_aware_eskf import CorrelationAwareESKFBackend
from shield_vio.backends.eskf import ESKFBackend


def test_cloned_backend_propagates_joint_covariance_and_matches_baseline() -> None:
    baseline = ESKFBackend(gravity=np.zeros(3))
    backend = CorrelationAwareESKFBackend(gravity=np.zeros(3))
    for b in (baseline, backend):
        b.initialize(0)
    backend.clone_current_pose()
    initial = backend.joint_covariance()
    for t in (100_000_000, 200_000_000):
        for b in (baseline, backend):
            b.process_imu(t, np.array([1.0, 0.0, 0.0]), np.zeros(3))
    state = backend.snapshot()
    np.testing.assert_allclose(state.position, baseline.snapshot().position)
    np.testing.assert_allclose(state.covariance, baseline.snapshot().covariance, atol=1e-9)
    joint = backend.joint_covariance()
    np.testing.assert_allclose(joint[15:, 15:], initial[15:, 15:])
    assert np.linalg.eigvalsh(joint).min() >= -1e-12


def test_relative_update_and_reclone_lifecycle() -> None:
    backend = CorrelationAwareESKFBackend(gravity=np.zeros(3))
    backend.initialize(0)
    backend.clone_current_pose()
    backend.process_imu(1_000_000_000, np.array([1.0, 0.0, 0.0]), np.zeros(3))
    with pytest.raises(ValueError, match="timestamp"):
        backend.process_relative_pose(1, np.zeros(3), np.eye(3), np.eye(6))
    state = backend.process_relative_pose(
        1_000_000_000, np.array([0.2, 0.0, 0.0]), np.eye(3), 0.001 * np.eye(6)
    )
    assert abs(state.position[0] - 0.2) < 0.3
    assert backend.health().innovation_nis is not None
    backend.clone_current_pose()
    joint = backend.joint_covariance()
    np.testing.assert_allclose(joint[:15, :15], state.covariance)
    backend.initialize(0)
    with pytest.raises(RuntimeError, match="No active"):
        backend.joint_covariance()
