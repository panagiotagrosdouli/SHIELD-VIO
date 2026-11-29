"""Experimental ESKF backend with one stochastic pose clone."""
from __future__ import annotations

import numpy as np

from shield_vio.backends.base import EstimatorState
from shield_vio.backends.eskf import ESKFBackend
from shield_vio.core.math import quat_to_rot
from shield_vio.estimation.eskf import InnovationRecord
from shield_vio.estimation.stochastic_cloning import (
    PoseClone,
    clone_nominal_state,
    cloned_linear_update,
    inject_joint_correction,
    propagate_cloned_covariance,
    relative_pose_residual,
)


class CorrelationAwareESKFBackend(ESKFBackend):
    """Opt-in research backend; use relative updates while a clone is active."""

    _clone: PoseClone | None = None
    _joint_covariance: np.ndarray | None = None

    @property
    def name(self) -> str:
        return "correlation_aware_eskf"

    def initialize(self, timestamp_ns: int) -> EstimatorState:
        state = super().initialize(timestamp_ns)
        self._clone = None
        self._joint_covariance = None
        return state

    def clone_current_pose(self) -> None:
        self._require_initialized()
        self._clone, self._joint_covariance = clone_nominal_state(self._state)

    def joint_covariance(self) -> np.ndarray:
        if self._joint_covariance is None:
            raise RuntimeError("No active pose clone")
        return self._joint_covariance.copy()

    def initialize_from_stationary_imu(
        self, accelerations: np.ndarray, angular_velocities: np.ndarray, **kwargs
    ) -> EstimatorState:
        if self._clone is not None:
            raise RuntimeError("Initialize gravity before cloning a pose")
        return super().initialize_from_stationary_imu(accelerations, angular_velocities, **kwargs)

    def process_imu(
        self,
        timestamp_ns: int,
        linear_acceleration_m_s2: np.ndarray,
        angular_velocity_rad_s: np.ndarray,
    ) -> EstimatorState:
        if self._joint_covariance is None:
            return super().process_imu(
                timestamp_ns, linear_acceleration_m_s2, angular_velocity_rad_s
            )
        previous = self._require_initialized()
        if timestamp_ns <= previous:
            raise ValueError("IMU timestamps must be strictly increasing")
        state, transition, noise = self._filter.propagate_with_transition(
            self._state, linear_acceleration_m_s2, angular_velocity_rad_s,
            (timestamp_ns - previous) * 1e-9,
        )
        joint = propagate_cloned_covariance(self._joint_covariance, transition, noise)
        state.covariance = joint[:15, :15].copy()
        self._state = state
        self._joint_covariance = joint
        self._timestamp_ns = int(timestamp_ns)
        self._propagated_imu_samples += 1
        return self.snapshot()

    def process_visual_update(
        self, timestamp_ns: int, residual: np.ndarray,
        measurement_matrix: np.ndarray, measurement_covariance: np.ndarray,
    ) -> EstimatorState:
        if self._clone is not None:
            raise RuntimeError("Use relative pose updates while a clone is active")
        return super().process_visual_update(
            timestamp_ns, residual, measurement_matrix, measurement_covariance
        )

    def process_relative_pose(
        self, timestamp_ns: int, translation: np.ndarray,
        rotation: np.ndarray, measurement_covariance: np.ndarray,
    ) -> EstimatorState:
        """Fuse a relative body pose at the propagated state timestamp."""
        if timestamp_ns != self._require_initialized():
            raise ValueError("Relative pose must match the propagated state timestamp")
        if self._clone is None or self._joint_covariance is None:
            raise RuntimeError("Relative pose update requires an active clone")
        residual, h = relative_pose_residual(
            self._state.position, quat_to_rot(self._state.orientation),
            self._clone.position, quat_to_rot(self._clone.orientation),
            translation, rotation,
        )
        noise = np.asarray(measurement_covariance, dtype=float)
        prior = self._joint_covariance
        correction, posterior, nis = cloned_linear_update(prior, residual, h, noise)
        state, clone, joint = inject_joint_correction(
            self._state, self._clone, posterior, correction
        )
        self._state, self._clone, self._joint_covariance = state, clone, joint
        self._filter.last_innovation = InnovationRecord(residual, h @ prior @ h.T + noise, nis)
        return self.snapshot()
