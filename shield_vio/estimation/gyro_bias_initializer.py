"""Experimental constant gyro bias fit; no automatic estimator acceptance."""
from dataclasses import dataclass

import numpy as np
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation


@dataclass(frozen=True)
class GyroBiasFit:
    bias_rps: np.ndarray
    residual_rmse_rad: float
    jacobian_singular_values: np.ndarray
    solver_success: bool
    edge_count: int


def fit_gyro_bias(
    edges: list[tuple[np.ndarray, np.ndarray, np.ndarray]],
    *,
    residual_scale_rad: float = 0.01,
    max_bias_rps: float = 0.25,
) -> GyroBiasFit:
    """Fit body-frame bias from (gyro samples, dt, visual relative rotation).

    Each edge uses left endpoint samples over its exact interval. The caller
    must enforce causal timestamps, contiguous support and calibrated frames.
    Solver success alone does not authorize initialization.
    """
    if len(edges) < 3:
        raise ValueError("At least three matched edges required")
    if not np.isfinite(residual_scale_rad) or residual_scale_rad <= 0:
        raise ValueError("Invalid residual scale")
    if not np.isfinite(max_bias_rps) or max_bias_rps <= 0:
        raise ValueError("Invalid bias bound")
    checked = []
    for gyro, dt, visual in edges:
        gyro, dt, visual = map(lambda x: np.asarray(x, dtype=float), (gyro, dt, visual))
        if (dt.ndim != 1 or not dt.size or gyro.shape != (dt.size, 3)
                or visual.shape != (3, 3)):
            raise ValueError("Invalid edge shapes")
        if (not all(np.all(np.isfinite(x)) for x in (gyro, dt, visual))
                or np.any(dt <= 0)):
            raise ValueError("Invalid edge samples")
        if (not np.allclose(visual.T @ visual, np.eye(3), atol=1e-6)
                or not np.isclose(np.linalg.det(visual), 1.0, atol=1e-6)):
            raise ValueError("Visual rotation must belong to SO(3)")
        checked.append((gyro, dt, Rotation.from_matrix(visual)))

    def residual(bias: np.ndarray) -> np.ndarray:
        values = []
        for gyro, dt, visual in checked:
            integrated = Rotation.identity()
            for rate, step in zip(gyro, dt, strict=True):
                integrated = integrated * Rotation.from_rotvec((rate - bias) * step)
            values.append((integrated.inv() * visual).as_rotvec())
        return np.concatenate(values) / residual_scale_rad

    result = least_squares(
        residual, np.zeros(3), bounds=(-max_bias_rps, max_bias_rps),
        loss="soft_l1", max_nfev=200,
    )
    errors = residual(result.x).reshape(-1, 3) * residual_scale_rad
    return GyroBiasFit(
        bias_rps=result.x.copy(),
        residual_rmse_rad=float(np.sqrt(np.mean(np.sum(errors**2, axis=1)))),
        jacobian_singular_values=np.linalg.svd(result.jac, compute_uv=False),
        solver_success=bool(result.success),
        edge_count=len(checked),
    )
