"""ROS-facing, middleware-independent runtime logic used by Jazzy nodes.

Keeping policy and degradation transforms independent of rclpy makes the safety
state transitions and sensor perturbations executable in the regular test suite.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import IntEnum

import cv2
import numpy as np

from shield_vio.features.health_vector import FEATURE_NAMES, build_causal_health_features


class ShieldLevel(IntEnum):
    NORMAL = 0
    SLOW = 1
    HOLD = 2
    HALT = 3
    EMERGENCY_STOP = 4


@dataclass(frozen=True)
class ShieldDecision:
    level: ShieldLevel
    speed_fraction: float
    cancel_navigation: bool
    emergency_stop: bool
    request_relocalization: bool
    reason: str


@dataclass(frozen=True)
class SupervisorConfig:
    slow_probability: float = 0.20
    hold_probability: float = 0.50
    halt_probability: float = 0.80
    emergency_probability: float = 0.98
    slow_speed_fraction: float = 0.45
    stale_hold_s: float = 0.30
    stale_halt_s: float = 1.00
    clear_probability: float = 0.10
    clear_samples: int = 5

    def __post_init__(self) -> None:
        thresholds = (
            self.slow_probability,
            self.hold_probability,
            self.halt_probability,
            self.emergency_probability,
        )
        if not (0.0 < thresholds[0] < thresholds[1] < thresholds[2] < thresholds[3] <= 1.0):
            raise ValueError("risk thresholds must be strictly increasing in (0, 1]")
        if not 0.0 < self.slow_speed_fraction < 1.0:
            raise ValueError("slow_speed_fraction must be in (0, 1)")
        if self.stale_hold_s <= 0 or self.stale_halt_s <= self.stale_hold_s:
            raise ValueError("stale_halt_s must exceed positive stale_hold_s")
        if not 0.0 <= self.clear_probability < self.slow_probability:
            raise ValueError("clear_probability must be below slow_probability")
        if self.clear_samples < 1:
            raise ValueError("clear_samples must be positive")


class NavigationSupervisorPolicy:
    """Hysteretic supervisory policy; not a certified safety controller.

    Degradation escalates immediately. Recovery from a protective state needs
    multiple low-risk samples. A stale risk stream causes HOLD, then HALT.
    """

    def __init__(self, config: SupervisorConfig | None = None) -> None:
        self.config = config or SupervisorConfig()
        self.level = ShieldLevel.NORMAL
        self._clear_count = 0

    def update(
        self,
        probabilities: np.ndarray | list[float] | tuple[float, ...] | None,
        *,
        horizons_s: np.ndarray | list[float] | tuple[float, ...] | None = None,
        age_s: float = 0.0,
    ) -> ShieldDecision:
        if not np.isfinite(age_s) or age_s < 0:
            raise ValueError("risk age must be finite and non-negative")
        unavailable = probabilities is None
        if age_s >= self.config.stale_halt_s:
            requested = ShieldLevel.HALT
            reason = "failure-risk data exceeded stale halt timeout"
        elif age_s >= self.config.stale_hold_s:
            requested = ShieldLevel.HOLD
            reason = "failure-risk data exceeded stale hold timeout"
        elif probabilities is None:
            requested = ShieldLevel.HOLD
            reason = "failure-risk estimate is unavailable"
        else:
            risks = np.asarray(probabilities, dtype=float).reshape(-1)
            horizons = np.asarray(horizons_s, dtype=float).reshape(-1) if horizons_s is not None else np.empty(0)
            if (
                not len(risks)
                or not np.all(np.isfinite(risks))
                or np.any((risks < 0.0) | (risks > 1.0))
                or horizons.shape != risks.shape
                or not np.all(np.isfinite(horizons))
                or np.any(horizons <= 0.0)
            ):
                raise ValueError("risk probabilities and horizons must be valid paired vectors")
            peak = float(np.max(risks))
            cfg = self.config
            if peak >= cfg.emergency_probability:
                requested, reason = ShieldLevel.EMERGENCY_STOP, "risk crossed emergency threshold"
            elif peak >= cfg.halt_probability:
                requested, reason = ShieldLevel.HALT, "risk crossed halt threshold"
            elif peak >= cfg.hold_probability:
                requested, reason = ShieldLevel.HOLD, "risk crossed hold threshold"
            elif peak >= cfg.slow_probability:
                requested, reason = ShieldLevel.SLOW, "risk crossed slow threshold"
            elif peak <= cfg.clear_probability:
                self._clear_count += 1
                if self._clear_count >= cfg.clear_samples:
                    requested, reason = ShieldLevel.NORMAL, "risk stayed below clear threshold"
                else:
                    requested, reason = self.level, "waiting for hysteresis clear samples"
            else:
                self._clear_count = 0
                requested, reason = self.level, "risk remains in hysteresis band"

        if unavailable and requested < self.level:
            requested = self.level
        if requested > self.level:
            self.level = requested
            self._clear_count = 0
        elif requested < self.level:
            if requested is ShieldLevel.NORMAL and self._clear_count >= self.config.clear_samples:
                self.level = requested
                self._clear_count = 0
            elif requested >= ShieldLevel.HOLD:
                self.level = requested
                self._clear_count = 0

        level = self.level
        speed = {
            ShieldLevel.NORMAL: 1.0,
            ShieldLevel.SLOW: self.config.slow_speed_fraction,
            ShieldLevel.HOLD: 0.0,
            ShieldLevel.HALT: 0.0,
            ShieldLevel.EMERGENCY_STOP: 0.0,
        }[level]
        return ShieldDecision(
            level=level,
            speed_fraction=speed,
            cancel_navigation=level >= ShieldLevel.HOLD,
            emergency_stop=level is ShieldLevel.EMERGENCY_STOP,
            request_relocalization=level >= ShieldLevel.HOLD,
            reason=reason,
        )


class CausalHealthFeatureBuilder:
    """Build the repository's canonical causal 20-feature vector online."""

    def __init__(self, history_seconds: float = 1.0) -> None:
        if not np.isfinite(history_seconds) or history_seconds <= 0.0:
            raise ValueError("history_seconds must be finite and positive")
        self.history_seconds = float(history_seconds)
        self._health_rows: list[dict[str, str]] = []
        self._visual_rows: list[dict[str, str]] = []

    @property
    def feature_names(self) -> tuple[str, ...]:
        return FEATURE_NAMES

    def append(self, row: dict[str, object]) -> tuple[int, np.ndarray] | None:
        """Append a timestamped estimator-health record and return its features."""
        timestamp_ns = int(row["timestamp_ns"])
        health = {
            "frame_timestamp_ns": str(timestamp_ns),
            "covariance_trace": _number_text(row, "covariance_trace"),
            "covariance_condition_number": _number_text(row, "covariance_condition_number"),
            "innovation_nis": _optional_number_text(row, "innovation_nis"),
            "tracking_status": str(row.get("tracking_status", "unknown")),
        }
        self._health_rows.append(health)
        earliest = timestamp_ns - int(self.history_seconds * 1e9)
        self._health_rows = [row for row in self._health_rows if int(row["frame_timestamp_ns"]) >= earliest]
        self._visual_rows = [row for row in self._visual_rows if int(row["frame_timestamp_ns"]) >= earliest]
        if len(self._health_rows) < 2:
            return None

        if bool(row.get("visual_update_available", False)):
            self._visual_rows.append(
                {
                    "frame_timestamp_ns": str(timestamp_ns),
                    "detected_features": _number_text(row, "detected_features"),
                    "tracked_features": _number_text(row, "tracked_features"),
                    "correspondence_count": _number_text(row, "correspondence_count"),
                    "inlier_count": _number_text(row, "inlier_count"),
                    "inlier_ratio": _number_text(row, "inlier_ratio"),
                }
            )
        matrix = build_causal_health_features(
            self._health_rows,
            self._visual_rows,
            history_seconds=self.history_seconds,
        )
        if matrix.max_source_timestamps_ns[-1] > timestamp_ns:
            raise RuntimeError("causal feature builder observed a future-dated source")
        return timestamp_ns, matrix.values[-1].copy()


@dataclass(frozen=True)
class DegradationConfig:
    """Independent camera/IMU perturbations for controlled replay or simulation."""

    camera_dropout_probability: float = 0.0
    camera_brightness_scale: float = 1.0
    camera_gamma: float = 1.0
    camera_contrast_scale: float = 1.0
    camera_texture_scale: float = 1.0
    camera_motion_blur_px: int = 0
    camera_noise_std_px: float = 0.0
    camera_timestamp_offset_ns: int = 0
    accel_bias_mps2: tuple[float, float, float] = (0.0, 0.0, 0.0)
    gyro_bias_rps: tuple[float, float, float] = (0.0, 0.0, 0.0)
    accel_noise_std_mps2: float = 0.0
    gyro_noise_std_rps: float = 0.0
    imu_dropout_probability: float = 0.0
    timestamp_offset_ns: int = 0

    def __post_init__(self) -> None:
        for value in (self.camera_dropout_probability, self.imu_dropout_probability):
            if not np.isfinite(value) or not 0.0 <= value <= 1.0:
                raise ValueError("dropout probabilities must be in [0, 1]")
        photometric = (
            self.camera_brightness_scale,
            self.camera_gamma,
            self.camera_contrast_scale,
            self.camera_noise_std_px,
            self.accel_noise_std_mps2,
            self.gyro_noise_std_rps,
        )
        if not np.all(np.isfinite(photometric)):
            raise ValueError("photometric scales and sensor noise must be finite")
        if self.camera_brightness_scale < 0.0 or self.camera_gamma <= 0.0:
            raise ValueError("camera brightness must be non-negative and gamma positive")
        if self.camera_contrast_scale < 0.0 or self.camera_motion_blur_px < 0:
            raise ValueError("camera contrast must be non-negative and blur length non-negative")
        if not np.isfinite(self.camera_texture_scale) or not 0.0 <= self.camera_texture_scale <= 1.0:
            raise ValueError("camera_texture_scale must be in [0, 1]")
        if self.camera_noise_std_px < 0 or self.accel_noise_std_mps2 < 0 or self.gyro_noise_std_rps < 0:
            raise ValueError("sensor noise standard deviations must be non-negative")
        if np.asarray(self.accel_bias_mps2).shape != (3,) or np.asarray(self.gyro_bias_rps).shape != (3,):
            raise ValueError("IMU biases must be 3-vectors")
        if not np.all(np.isfinite(self.accel_bias_mps2)) or not np.all(np.isfinite(self.gyro_bias_rps)):
            raise ValueError("IMU biases must be finite")


class SensorDegrader:
    """Seeded sensor perturbation model; frame dropout returns ``None``."""

    def __init__(self, config: DegradationConfig | None = None, seed: int = 0) -> None:
        self.config = config or DegradationConfig()
        self.rng = np.random.default_rng(seed)

    def image(self, image: np.ndarray) -> np.ndarray | None:
        data = np.asarray(image)
        if data.ndim not in (2, 3) or data.size == 0:
            raise ValueError("image must be non-empty 2-D or 3-D data")
        if data.dtype != np.uint8:
            raise ValueError("camera degradation currently supports uint8 image encodings only")
        if self.rng.random() < self.config.camera_dropout_probability:
            return None
        gray_or_color = data.astype(np.float32)
        cfg = self.config
        if cfg.camera_contrast_scale != 1.0:
            mean = np.mean(gray_or_color, axis=(0, 1), keepdims=True)
            gray_or_color = mean + cfg.camera_contrast_scale * (gray_or_color - mean)
        if cfg.camera_gamma != 1.0:
            normalized = np.clip(gray_or_color / 255.0, 0.0, 1.0)
            gray_or_color = np.power(normalized, cfg.camera_gamma) * 255.0
        gray_or_color *= cfg.camera_brightness_scale
        if cfg.camera_motion_blur_px >= 2:
            size = int(cfg.camera_motion_blur_px)
            kernel = np.zeros((size, size), dtype=np.float32)
            kernel[size // 2, :] = 1.0 / size
            gray_or_color = cv2.filter2D(gray_or_color, -1, kernel)
        if cfg.camera_texture_scale < 1.0:
            smooth = cv2.GaussianBlur(gray_or_color, (0, 0), sigmaX=3.0, sigmaY=3.0)
            gray_or_color = cv2.addWeighted(
                gray_or_color, cfg.camera_texture_scale, smooth, 1.0 - cfg.camera_texture_scale, 0.0
            )
        if cfg.camera_noise_std_px:
            gray_or_color += self.rng.normal(0.0, cfg.camera_noise_std_px, gray_or_color.shape)
        return np.clip(gray_or_color, 0.0, 255.0).astype(data.dtype)

    def image_record(self, timestamp_ns: int, image: np.ndarray) -> tuple[int, np.ndarray] | None:
        """Apply image effects and a deliberate camera timestamp offset."""
        if timestamp_ns < 0:
            raise ValueError("timestamp_ns must be non-negative")
        result = self.image(image)
        if result is None:
            return None
        shifted = int(timestamp_ns) + int(self.config.camera_timestamp_offset_ns)
        if shifted < 0:
            raise ValueError("camera timestamp offset produced a negative timestamp")
        return shifted, result

    def imu(
        self,
        timestamp_ns: int,
        acceleration_mps2: np.ndarray,
        angular_velocity_rps: np.ndarray,
    ) -> tuple[int, np.ndarray, np.ndarray] | None:
        if timestamp_ns < 0:
            raise ValueError("timestamp_ns must be non-negative")
        acceleration = np.asarray(acceleration_mps2, dtype=float).reshape(3)
        angular_velocity = np.asarray(angular_velocity_rps, dtype=float).reshape(3)
        if not np.all(np.isfinite(acceleration)) or not np.all(np.isfinite(angular_velocity)):
            raise ValueError("IMU samples must be finite")
        cfg = self.config
        if self.rng.random() < cfg.imu_dropout_probability:
            return None
        acceleration = acceleration + np.asarray(cfg.accel_bias_mps2)
        angular_velocity = angular_velocity + np.asarray(cfg.gyro_bias_rps)
        acceleration += self.rng.normal(0.0, cfg.accel_noise_std_mps2, size=3)
        angular_velocity += self.rng.normal(0.0, cfg.gyro_noise_std_rps, size=3)
        shifted = timestamp_ns + int(cfg.timestamp_offset_ns)
        if shifted < 0:
            raise ValueError("IMU timestamp offset produced a negative timestamp")
        return shifted, acceleration, angular_velocity


def _number_text(row: dict[str, object], key: str) -> str:
    value = float(row.get(key, 0.0))
    if not np.isfinite(value):
        raise ValueError(f"{key} must be finite")
    return format(value, ".17g")


def _optional_number_text(row: dict[str, object], key: str) -> str:
    value = row.get(key)
    if value is None or value == "":
        return ""
    return _number_text(row, key)
