"""Array-level stereo/IMU estimator core used by the ROS 2 lifecycle node."""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass

import numpy as np

from shield_vio.backends.correlation_aware_eskf import CorrelationAwareESKFBackend
from shield_vio.core.math import quat_to_rot
from shield_vio.experiments.stereo_pnp_visual_provider import relative_body_transform
from shield_vio.imu.model import IMUNoiseModel
from shield_vio.vision.stereo_pnp import StereoLandmarks, StereoPnPFrontend


@dataclass(frozen=True)
class CoreResult:
    timestamp_ns: int
    state: object
    health: object
    camera_imu_lag_s: float
    visual_update_available: bool
    detected_features: int
    tracked_features: int
    correspondence_count: int
    inlier_count: int
    inlier_ratio: float
    reprojection_rmse_px: float
    status_message: str


class StereoEstimatorCore:
    """Stereo PnP + cloned-state ESKF with explicit timestamp and frame checks.

    IMU inputs are transformed from ``imu`` axes into ``base_link`` axes before
    propagation. The IMU lever-arm acceleration term is not modeled; keep the
    IMU close to the base origin or account for that term in upstream calibration.
    """

    def __init__(
        self,
        *,
        left_camera_matrix: np.ndarray,
        right_camera_matrix: np.ndarray,
        rotation_right_left: np.ndarray,
        translation_right_left_m: np.ndarray,
        transform_base_camera: np.ndarray,
        rotation_base_imu: np.ndarray | None = None,
        gravity_mps2: np.ndarray | None = None,
        accel_noise_density: float = 0.08,
        gyro_noise_density: float = 0.004,
        position_std_m: float = 0.08,
        rotation_std_rad: float = 0.04,
        max_camera_imu_lag_s: float = 0.02,
        max_imu_samples: int = 100_000,
        max_features: int = 1000,
    ) -> None:
        if not np.isfinite(max_camera_imu_lag_s) or max_camera_imu_lag_s <= 0.0:
            raise ValueError("max_camera_imu_lag_s must be finite and positive")
        if max_imu_samples < 10:
            raise ValueError("max_imu_samples must be at least 10")
        if max_features < 8:
            raise ValueError("max_features must be at least 8")
        transform = np.asarray(transform_base_camera, dtype=float)
        if transform.shape != (4, 4) or not np.all(np.isfinite(transform)):
            raise ValueError("transform_base_camera must be finite and 4x4")
        if not np.allclose(transform[3], [0.0, 0.0, 0.0, 1.0], atol=1e-9):
            raise ValueError("transform_base_camera must be homogeneous")
        rotation = transform[:3, :3]
        if not np.allclose(rotation.T @ rotation, np.eye(3), atol=1e-5) or np.linalg.det(rotation) <= 0:
            raise ValueError("transform_base_camera must contain a proper rotation")
        self.transform_base_camera = transform.copy()
        self.rotation_base_imu = np.eye(3) if rotation_base_imu is None else np.asarray(rotation_base_imu, dtype=float)
        if self.rotation_base_imu.shape != (3, 3) or not np.allclose(
            self.rotation_base_imu.T @ self.rotation_base_imu, np.eye(3), atol=1e-5
        ) or np.linalg.det(self.rotation_base_imu) <= 0:
            raise ValueError("rotation_base_imu must be a proper rotation")
        self.max_camera_imu_lag_s = float(max_camera_imu_lag_s)
        self.max_imu_samples = int(max_imu_samples)
        self.position_std_m = float(position_std_m)
        self.rotation_std_rad = float(rotation_std_rad)
        if self.position_std_m <= 0.0 or self.rotation_std_rad <= 0.0:
            raise ValueError("visual pose standard deviations must be positive")
        self.gravity = np.array([0.0, 0.0, -9.80665]) if gravity_mps2 is None else np.asarray(gravity_mps2, dtype=float)
        if self.gravity.shape != (3,) or not np.all(np.isfinite(self.gravity)):
            raise ValueError("gravity_mps2 must be a finite 3-vector")
        self.frontend = StereoPnPFrontend(
            left_camera_matrix,
            right_camera_matrix,
            rotation_right_left,
            translation_right_left_m,
            max_features=max_features,
        )
        self.backend = CorrelationAwareESKFBackend(
            noise=IMUNoiseModel(
                accel_noise_density=accel_noise_density,
                gyro_noise_density=gyro_noise_density,
            ),
            gravity=self.gravity,
        )
        self._imu: deque[tuple[int, np.ndarray, np.ndarray]] = deque(maxlen=self.max_imu_samples)
        self._initialization_samples: deque[tuple[int, np.ndarray, np.ndarray]] = deque(maxlen=400)
        self._previous_landmarks: StereoLandmarks | None = None
        self._last_imu_timestamp_ns: int | None = None
        self._last_camera_timestamp_ns: int | None = None
        self._initialized = False
        self._visual = (False, 0, 0, 0, 0, 0.0, 0.0)
        self._status = "waiting for synchronized camera and IMU data"

    @property
    def initialized(self) -> bool:
        return self._initialized

    def add_imu(
        self,
        timestamp_ns: int,
        acceleration_mps2: np.ndarray,
        angular_velocity_rps: np.ndarray,
    ) -> None:
        timestamp_ns = int(timestamp_ns)
        acceleration = np.asarray(acceleration_mps2, dtype=float).reshape(3)
        angular_velocity = np.asarray(angular_velocity_rps, dtype=float).reshape(3)
        if timestamp_ns < 0 or not np.all(np.isfinite(acceleration)) or not np.all(np.isfinite(angular_velocity)):
            raise ValueError("IMU timestamp and samples must be valid and finite")
        if self._last_imu_timestamp_ns is not None and timestamp_ns <= self._last_imu_timestamp_ns:
            raise ValueError("IMU timestamps must be strictly increasing")
        acceleration = self.rotation_base_imu @ acceleration
        angular_velocity = self.rotation_base_imu @ angular_velocity
        self._imu.append((timestamp_ns, acceleration, angular_velocity))
        self._last_imu_timestamp_ns = timestamp_ns

    def process_stereo(
        self, timestamp_ns: int, left_image: np.ndarray, right_image: np.ndarray
    ) -> CoreResult:
        timestamp_ns = int(timestamp_ns)
        if timestamp_ns < 0 or (
            self._last_camera_timestamp_ns is not None
            and timestamp_ns <= self._last_camera_timestamp_ns
        ):
            raise ValueError("stereo timestamps must be non-negative and strictly increasing")
        self._last_camera_timestamp_ns = timestamp_ns
        samples: list[tuple[int, np.ndarray, np.ndarray]] = []
        while self._imu and self._imu[0][0] <= timestamp_ns:
            samples.append(self._imu.popleft())
        if not self._initialized:
            self._initialization_samples.extend(samples)
            if len(self._initialization_samples) < 40:
                return self._result(timestamp_ns, 0.0, "waiting for first IMU sample")
            stationary = list(self._initialization_samples)[-40:]
            try:
                self.backend.initialize(stationary[-1][0])
                self.backend.initialize_from_stationary_imu(
                    np.stack([sample[1] for sample in stationary]),
                    np.stack([sample[2] for sample in stationary]),
                )
            except ValueError as exc:
                return self._result(timestamp_ns, 0.0, f"waiting for stationary IMU initialization: {exc}")
            state_rotation = quat_to_rot(self.backend.snapshot().orientation_wxyz)
            mean_accel = np.mean([sample[1] for sample in stationary], axis=0)
            mean_gyro = np.mean([sample[2] for sample in stationary], axis=0)
            expected_accel = state_rotation.T @ -self.gravity
            self.backend.set_biases(mean_accel - expected_accel, mean_gyro)
            self._initialized = True
            self._initialization_samples.clear()
        else:
            current_ns = self.backend.snapshot().timestamp_ns
            for sample_ns, acceleration, gyro in samples:
                if sample_ns > current_ns:
                    self.backend.process_imu(sample_ns, acceleration, gyro)
                    current_ns = sample_ns

        if not self._initialized:
            return self._result(timestamp_ns, 0.0, "estimator is not initialized")
        state = self.backend.snapshot()
        lag_s = (timestamp_ns - state.timestamp_ns) * 1e-9
        if lag_s < 0.0:
            raise ValueError("camera timestamp precedes the propagated IMU state")
        if lag_s > self.max_camera_imu_lag_s:
            self._visual = (False, 0, 0, 0, 0, 0.0, 0.0)
            self._status = f"camera/IMU lag {lag_s:.6f}s exceeds configured maximum"
            return self._result(timestamp_ns, lag_s, self._status)

        left = _gray(left_image)
        right = _gray(right_image)
        current_landmarks = self.frontend.build_landmarks(left, right)
        previous = self._previous_landmarks
        self._previous_landmarks = current_landmarks
        self._visual = (False, current_landmarks.stereo_match_count, 0, 0, 0, 0.0, 0.0)
        self._status = "stereo frame accepted; waiting for a valid metric PnP update"

        if previous is not None:
            motion = self.frontend.estimate_motion(previous, left)
            if motion is not None and motion.inlier_count >= 8:
                relative = relative_body_transform(motion, self.transform_base_camera)
                covariance = np.diag(
                    [self.position_std_m**2] * 3 + [self.rotation_std_rad**2] * 3
                )
                self.backend.process_relative_pose(
                    state.timestamp_ns,
                    relative[:3, 3],
                    relative[:3, :3],
                    covariance,
                )
                self._visual = (
                    True,
                    current_landmarks.stereo_match_count,
                    motion.correspondence_count,
                    motion.correspondence_count,
                    motion.inlier_count,
                    motion.inlier_count / max(motion.correspondence_count, 1),
                    motion.reprojection_rmse_px,
                )
                self._status = "metric stereo PnP update accepted"
            else:
                self._status = "metric stereo PnP update unavailable or below inlier gate"

        # A fresh clone and landmark set define the next relative-pose interval.
        # Failed visual updates remain observable in health and are not fabricated.
        self.backend.clone_current_pose()
        return self._result(timestamp_ns, lag_s, self._status)

    def reset(self, *, reset_biases: bool = True) -> None:
        if not self._initialized:
            self._previous_landmarks = None
            self._imu.clear()
            self._initialization_samples.clear()
            self._status = "reset before initialization"
            return
        previous = self.backend.snapshot()
        timestamp_ns = previous.timestamp_ns
        self.backend.initialize(timestamp_ns)
        if not reset_biases:
            self.backend.set_biases(
                previous.accel_bias,
                previous.gyro_bias,
                previous.covariance[9:15, 9:15],
            )
        self.backend.clone_current_pose()
        self._previous_landmarks = None
        self._initialization_samples.clear()
        self._status = "estimator reset; pose origin restarted"

    def _result(self, timestamp_ns: int, lag_s: float, status: str) -> CoreResult:
        state = self.backend.snapshot() if self._initialized else None
        health = self.backend.health() if self._initialized else None
        visual, detected, tracked, correspondences, inliers, ratio, rmse = self._visual
        return CoreResult(
            timestamp_ns=timestamp_ns,
            state=state,
            health=health,
            camera_imu_lag_s=float(lag_s),
            visual_update_available=visual,
            detected_features=detected,
            tracked_features=tracked,
            correspondence_count=correspondences,
            inlier_count=inliers,
            inlier_ratio=ratio,
            reprojection_rmse_px=rmse,
            status_message=status,
        )


def _gray(image: np.ndarray) -> np.ndarray:
    data = np.asarray(image)
    if data.ndim == 3:
        import cv2

        data = cv2.cvtColor(data, cv2.COLOR_BGR2GRAY)
    if data.ndim != 2 or data.size == 0:
        raise ValueError("stereo images must be non-empty 2-D or BGR arrays")
    if data.dtype != np.uint8:
        if not np.all(np.isfinite(data)):
            raise ValueError("stereo image contains non-finite values")
        data = np.clip(data, 0, 255).astype(np.uint8)
    return data
