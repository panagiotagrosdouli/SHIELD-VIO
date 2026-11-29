"""Experimental one-pose stochastic cloning covariance primitives.

State order: current 15D ESKF error followed by cloned world position and
right-multiplicative body attitude error (6D). No runner integration yet.
"""
from __future__ import annotations

import numpy as np

from shield_vio.core.math import skew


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
