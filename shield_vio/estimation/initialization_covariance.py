"""Experimental covariance transport, not a calibrated uncertainty estimator."""
import numpy as np


def transport_initial_covariance(
    joint_covariance: np.ndarray,
    terminal_jacobian: np.ndarray,
    independent_covariance: np.ndarray,
) -> np.ndarray:
    """Map joint input errors to terminal 15D ESKF errors.

    The caller supplies the full joint covariance (including correlations),
    the Jacobian in the actual backend error convention, and independent
    additive uncertainty including any required gauge prior. No independence
    between fitted parameters is assumed. The additive term must not double
    count uncertainty already represented in the joint input.
    """
    c = np.asarray(joint_covariance, dtype=float)
    j = np.asarray(terminal_jacobian, dtype=float)
    q = np.asarray(independent_covariance, dtype=float)
    if c.ndim != 2 or c.shape[0] != c.shape[1] or c.shape[0] == 0:
        raise ValueError("Invalid joint covariance shape")
    if j.shape != (15, c.shape[0]) or q.shape != (15, 15):
        raise ValueError("Invalid terminal covariance dimensions")
    if not all(np.all(np.isfinite(x)) for x in (c, j, q)):
        raise ValueError("Nonfinite covariance input")
    for matrix in (c, q):
        scale = max(float(np.max(np.abs(matrix))), np.finfo(float).tiny)
        if not np.allclose(matrix, matrix.T, rtol=0, atol=1e-10 * scale):
            raise ValueError("Covariance must be symmetric")
        if np.min(np.linalg.eigvalsh((matrix + matrix.T) / 2)) < -1e-10 * scale:
            raise ValueError("Covariance must be positive semidefinite")
    p = j @ ((c + c.T) / 2) @ j.T + (q + q.T) / 2
    p = (p + p.T) / 2
    if not np.all(np.isfinite(p)):
        raise ValueError("Nonfinite terminal covariance")
    if np.min(np.linalg.eigvalsh(p)) <= 0:
        raise ValueError("Terminal covariance requires a positive definite prior")
    return p
