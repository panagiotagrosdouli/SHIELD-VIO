"""Unconstrained metric translation fit for initialization diagnostics."""
from dataclasses import dataclass

import numpy as np
from scipy.linalg import null_space
from scipy.optimize import minimize


@dataclass(frozen=True)
class TranslationFit:
    velocity_mps: np.ndarray
    gravity_mps2: np.ndarray
    accel_bias_mps2: np.ndarray
    singular_values: np.ndarray
    rank: int
    position_rmse_m: float
    gravity_constrained: bool = False
    solver_success: bool = True


def fit_translation(
    times_s: np.ndarray,
    positions_m: np.ndarray,
    rotations: np.ndarray,
    accelerations_mps2: np.ndarray,
    *,
    gravity_magnitude_mps2: float | None = None,
) -> TranslationFit:
    """Fit v0, gravity and constant body bias using metric body positions.

    Rotations map body to anchored world. Acceleration and rotation are
    held constant on each left-endpoint interval. Inputs must be causal,
    synchronized and expressed at the IMU origin. Gravity is optionally magnitude-constrained.
    This diagnostic is not an accepted initializer.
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
    success = True
    if gravity_magnitude_mps2 is not None:
        magnitude = gravity_magnitude_mps2
        if not np.isfinite(magnitude) or magnitude <= 0:
            raise ValueError("Invalid gravity magnitude")
        norm = np.linalg.norm(solution[3:6])
        solution[3:6] = (
            solution[3:6] * magnitude / norm if norm > 1e-12
            else np.array([0.0, 0.0, -magnitude])
        )

        def objective(x):
            error = design @ x - target
            return 0.5 * float(error @ error)

        def gradient(x):
            return design.T @ (design @ x - target)

        def constraint(x):
            return float(x[3:6] @ x[3:6] - magnitude**2)

        def constraint_jacobian(x):
            return np.r_[np.zeros(3), 2 * x[3:6], np.zeros(3)]

        result = minimize(
            objective, solution, jac=gradient, method="SLSQP",
            constraints=[{"type": "eq", "fun": constraint, "jac": constraint_jacobian}],
            options={"ftol": 1e-12, "maxiter": 300},
        )
        solution = result.x
        success = bool(result.success and np.all(np.isfinite(solution))
                       and abs(constraint(solution)) <= 1e-6 * magnitude**2)
        tangent = np.zeros((9, 8))
        tangent[:3, :3] = eye
        tangent[3:6, 3:5] = null_space(solution[3:6].reshape(1, 3))
        tangent[6:9, 5:8] = eye
        local_design = design @ tangent
        singular = np.linalg.svd(local_design, compute_uv=False)
        rank = np.linalg.matrix_rank(local_design)
    residual = (design @ solution - target).reshape(-1, 3)
    return TranslationFit(
        solution[:3], solution[3:6], solution[6:9], singular, int(rank),
        float(np.sqrt(np.mean(np.sum(residual**2, axis=1)))),
        gravity_magnitude_mps2 is not None, success,
    )


def assess_translation_fit(
    fit: TranslationFit,
    *,
    min_singular_value: float,
    max_condition_number: float,
    max_position_rmse_m: float,
    max_speed_mps: float,
    max_accel_bias_mps2: float,
    gravity_magnitude_mps2: float = 9.81,
    gravity_tolerance_mps2: float = 1e-4,
) -> tuple[bool, str]:
    """Local diagnostic screen; thresholds require development calibration."""
    limits = np.array([
        min_singular_value, max_condition_number, max_position_rmse_m,
        max_speed_mps, max_accel_bias_mps2, gravity_magnitude_mps2,
        gravity_tolerance_mps2,
    ])
    if not np.all(np.isfinite(limits)) or np.any(limits <= 0) or max_condition_number < 1:
        raise ValueError("Invalid acceptance thresholds")
    if not fit.gravity_constrained or not fit.solver_success:
        return False, "unconstrained_or_failed"
    vectors = [np.asarray(x) for x in (
        fit.velocity_mps, fit.gravity_mps2, fit.accel_bias_mps2,
    )]
    singular = np.asarray(fit.singular_values)
    if (any(x.shape != (3,) or not np.all(np.isfinite(x)) for x in vectors)
            or singular.shape != (8,) or not np.all(np.isfinite(singular))
            or not np.isfinite(fit.position_rmse_m) or fit.position_rmse_m < 0):
        return False, "invalid_fit"
    if fit.rank != 8 or np.min(singular) < min_singular_value:
        return False, "insufficient_sensitivity"
    if np.max(singular) / np.min(singular) > max_condition_number:
        return False, "ill_conditioned"
    if abs(np.linalg.norm(vectors[1]) - gravity_magnitude_mps2) > gravity_tolerance_mps2:
        return False, "gravity_magnitude"
    if fit.position_rmse_m > max_position_rmse_m:
        return False, "excessive_residual"
    if np.linalg.norm(vectors[0]) > max_speed_mps:
        return False, "speed_limit"
    if np.linalg.norm(vectors[2]) > max_accel_bias_mps2:
        return False, "accel_bias_limit"
    return True, "accepted_local_screen"
