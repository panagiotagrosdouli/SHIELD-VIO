"""Unconstrained metric translation fit for initialization diagnostics."""
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class TranslationFit:
    velocity_mps: np.ndarray
    gravity_mps2: np.ndarray
    accel_bias_mps2: np.ndarray
    singular_values: np.ndarray
    rank: int
    position_rmse_m: float


def fit_translation(
    times_s: np.ndarray,
    positions_m: np.ndarray,
    rotations: np.ndarray,
    accelerations_mps2: np.ndarray,
) -> TranslationFit:
    """Fit v0, gravity and constant body bias using metric body positions.

    Rotations map body to anchored world. Acceleration and rotation are
    held constant on each left-endpoint interval. Inputs must be causal,
    synchronized and expressed at the IMU origin. Gravity is unconstrained:
    this diagnostic is not an accepted initializer.
    """
    t, p, r, a = map(
        lambda x: np.asarray(x, dtype=float),
        (times_s, positions_m, rotations, accelerations_mps2),
    )
    if t.ndim != 1 or t.size < 4:
        raise ValueError("At least four timestamps required")
    n = t.size
    if p.shape != (n, 3) or r.shape != (n - 1, 3, 3) or a.shape != (n - 1, 3):
        raise ValueError("Invalid input shapes")
    if not all(np.all(np.isfinite(x)) for x in (t, p, r, a)):
        raise ValueError("Nonfinite input")
    dt = np.diff(t)
    if np.any(dt <= 0):
        raise ValueError("Timestamps must increase")
    if (not np.allclose(r.transpose(0, 2, 1) @ r, np.eye(3), atol=1e-6)
            or not np.allclose(np.linalg.det(r), 1.0, atol=1e-6)):
        raise ValueError("Rotations must belong to SO(3)")
    eye = np.eye(3)
    known_p = np.zeros(3)
    known_v = np.zeros(3)
    bias_p = np.zeros((3, 3))
    bias_v = np.zeros((3, 3))
    blocks, targets = [], []
    for k, h in enumerate(dt):
        world_accel = r[k] @ a[k]
        known_p += known_v * h + 0.5 * world_accel * h**2
        known_v += world_accel * h
        bias_p += bias_v * h - 0.5 * r[k] * h**2
        bias_v -= r[k] * h
        elapsed = t[k + 1] - t[0]
        blocks.append(np.hstack((elapsed * eye, 0.5 * elapsed**2 * eye, bias_p.copy())))
        targets.append(p[k + 1] - p[0] - known_p)
    design = np.vstack(blocks)
    target = np.concatenate(targets)
    solution, _, rank, singular = np.linalg.lstsq(design, target, rcond=None)
    residual = (design @ solution - target).reshape(-1, 3)
    return TranslationFit(
        solution[:3], solution[3:6], solution[6:9], singular, int(rank),
        float(np.sqrt(np.mean(np.sum(residual**2, axis=1)))),
    )
