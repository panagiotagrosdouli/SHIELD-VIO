"""Experimental one-pose stochastic cloning covariance primitives.

State order: current 15D ESKF error followed by cloned world position and
right-multiplicative body attitude error (6D). No runner integration yet.
"""
from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

from shield_vio.core.math import quat_multiply, quat_to_rot, skew, small_angle_quat
from shield_vio.estimation.state import VIOState


def clone_pose_covariance(covariance: np.ndarray) -> np.ndarray:
    """Copy the pose error exactly, preserving cross covariance and rank."""
    p = np.asarray(covariance, dtype=float)
    if p.shape != (15, 15) or not np.all(np.isfinite(p)):
        raise ValueError("expected finite 15x15 covariance")
    j = np.eye(15)[[0, 1, 2, 6, 7, 8]]
    a = np.vstack((np.eye(15), j))
    return a @ p @ a.T


def propagate_cloned_covariance(
    covariance: np.ndarray, transition: np.ndarray, process_noise: np.ndarray
) -> np.ndarray:
    """Propagate current error and cross blocks; leave clone fixed."""
    p, f, q = (np.asarray(x, dtype=float) for x in (covariance, transition, process_noise))
    if p.shape != (21, 21) or f.shape != (15, 15) or q.shape != (15, 15):
        raise ValueError("invalid cloned propagation dimensions")
    a = np.eye(21)
    a[:15, :15] = f
    result = a @ p @ a.T
    result[:15, :15] += q
    return (result + result.T) / 2


def relative_position_model(
    position: np.ndarray, clone_position: np.ndarray, clone_rotation: np.ndarray
) -> tuple[np.ndarray, np.ndarray]:
    """Predict relative translation in the cloned body frame and its Jacobian."""
    rotation = np.asarray(clone_rotation, dtype=float)
    relative = rotation.T @ (np.asarray(position) - np.asarray(clone_position))
    h = np.zeros((3, 21))
    h[:, :3] = rotation.T
    h[:, 15:18] = -rotation.T
    h[:, 18:21] = skew(relative)
    return relative, h


def cloned_linear_update(
    covariance: np.ndarray,
    residual: np.ndarray,
    jacobian: np.ndarray,
    noise: np.ndarray,
) -> tuple[np.ndarray, np.ndarray, float]:
    """Return joint correction, Joseph covariance and NIS before error reset."""
    p, h, r, v = (
        np.asarray(x, dtype=float) for x in (covariance, jacobian, residual, noise)
    )
    if p.shape != (21, 21) or r.ndim != 1 or h.shape != (r.size, 21):
        raise ValueError("invalid cloned update dimensions")
    if v.shape != (r.size, r.size):
        raise ValueError("invalid measurement covariance dimensions")
    s = h @ p @ h.T + v
    k = np.linalg.solve(s, h @ p).T
    a = np.eye(21) - k @ h
    posterior = a @ p @ a.T + k @ v @ k.T
    return k @ r, (posterior + posterior.T) / 2, float(r @ np.linalg.solve(s, r))


def _so3_right_jacobian(vector: np.ndarray) -> np.ndarray:
    """Right Jacobian of Exp, stable for small correction angles."""
    angle = float(np.linalg.norm(vector))
    a = skew(vector)
    if angle < 1e-4:
        return np.eye(3) - (0.5 - angle**2 / 24) * a + (1 / 6 - angle**2 / 120) * (a @ a)
    return (
        np.eye(3)
        - (1 - np.cos(angle)) / angle**2 * a
        + (angle - np.sin(angle)) / angle**3 * (a @ a)
    )


def relative_pose_residual(
    position: np.ndarray,
    rotation: np.ndarray,
    clone_position: np.ndarray,
    clone_rotation: np.ndarray,
    measured_translation: np.ndarray,
    measured_rotation: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    """6D residual and negative residual derivative for right attitude errors.

    Measurement translation is in the clone body frame; rotation maps the
    current body frame into the clone body frame. Rotation noise is expressed
    in the log-residual tangent coordinates. The log branch near pi is excluded.
    """
    translation, h_translation = relative_position_model(
        position, clone_position, clone_rotation
    )
    relative_rotation = clone_rotation.T @ rotation
    error_rotation = relative_rotation.T @ measured_rotation
    error, _ = cv2.Rodrigues(error_rotation)
    error = error.reshape(3)
    if np.linalg.norm(error) >= np.pi - 1e-5:
        raise ValueError("relative rotation residual too close to log branch cut")
    # Log(Exp(-eta) Exp(error)) has derivative -J_l(error)^-1 eta.
    left_inverse = np.linalg.solve(_so3_right_jacobian(-error), np.eye(3))
    h_rotation = np.zeros((3, 21))
    h_rotation[:, 6:9] = left_inverse
    h_rotation[:, 18:21] = -left_inverse @ relative_rotation.T
    return (
        np.r_[measured_translation - translation, error],
        np.vstack((h_translation, h_rotation)),
    )


def reset_cloned_covariance(covariance: np.ndarray, correction: np.ndarray) -> np.ndarray:
    """Transport joint covariance after right-multiplicative attitude injection.

    Additive position, velocity and bias errors retain identity reset blocks.
    """
    p = np.asarray(covariance, dtype=float)
    dx = np.asarray(correction, dtype=float)
    if p.shape != (21, 21) or dx.shape != (21,):
        raise ValueError("invalid cloned reset dimensions")
    g = np.eye(21)
    for start in (6, 18):
        g[start:start + 3, start:start + 3] = _so3_right_jacobian(dx[start:start + 3])
    result = g @ p @ g.T
    return (result + result.T) / 2


@dataclass(frozen=True)
class PoseClone:
    """Previous nominal world position and body-to-world quaternion."""

    position: np.ndarray
    orientation: np.ndarray


def clone_nominal_state(state: VIOState) -> tuple[PoseClone, np.ndarray]:
    """Augment a nominal state without introducing independent clone noise."""
    return (
        PoseClone(state.position.copy(), state.orientation.copy()),
        clone_pose_covariance(state.covariance),
    )


def inject_joint_correction(
    state: VIOState,
    clone: PoseClone,
    covariance: np.ndarray,
    correction: np.ndarray,
) -> tuple[VIOState, PoseClone, np.ndarray]:
    """Inject the 21D correction and transport covariance to the new tangent."""
    dx = np.asarray(correction, dtype=float)
    if dx.shape != (21,) or not np.all(np.isfinite(dx)):
        raise ValueError("expected finite 21D correction")
    posterior = reset_cloned_covariance(covariance, dx)
    result = state.copy()
    result.position += dx[:3]
    result.velocity += dx[3:6]
    result.orientation = quat_multiply(result.orientation, small_angle_quat(dx[6:9]))
    result.accel_bias += dx[9:12]
    result.gyro_bias += dx[12:15]
    result.covariance = posterior[:15, :15].copy()
    corrected_clone = PoseClone(
        clone.position + dx[15:18],
        quat_multiply(clone.orientation, small_angle_quat(dx[18:21])),
    )
    return result, corrected_clone, posterior


def update_relative_pose(
    state: VIOState,
    clone: PoseClone,
    covariance: np.ndarray,
    translation: np.ndarray,
    rotation: np.ndarray,
    noise: np.ndarray,
) -> tuple[VIOState, PoseClone, np.ndarray, float]:
    """Apply one experimental relative pose observation to the joint state."""
    residual, jacobian = relative_pose_residual(
        state.position,
        quat_to_rot(state.orientation),
        clone.position,
        quat_to_rot(clone.orientation),
        translation,
        rotation,
    )
    correction, posterior, nis = cloned_linear_update(covariance, residual, jacobian, noise)
    state, clone, posterior = inject_joint_correction(state, clone, posterior, correction)
    return state, clone, posterior, nis
