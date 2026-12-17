"""Training-only, explicit missingness preprocessing for exploratory health models."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


def _validate(values, observed):
    x = np.asarray(values, dtype=float)
    mask = np.asarray(observed)
    if x.ndim != 2 or not x.shape[0] or not x.shape[1] or mask.shape != x.shape:
        raise ValueError("nonempty aligned matrices required")
    if mask.dtype != np.dtype(bool):
        raise ValueError("observed mask must be boolean")
    if not np.isfinite(x[mask]).all():
        raise ValueError("observed values must be finite")
    return x, mask


@dataclass(frozen=True)
class MissingnessPreprocessor:
    median: np.ndarray
    scale: np.ndarray
    fit_observed_count: np.ndarray

    @classmethod
    def fit(cls, values, observed, *, split: str):
        """Fit center and scale on observed training entries only.

        Never infer a statistic for a feature with no training observations.
        The split argument is a guard; the caller must verify sequence provenance.
        """
        if split != "train":
            raise ValueError("preprocessing statistics may be fitted only on train")
        x, mask = _validate(values, observed)
        counts = mask.sum(axis=0)
        if np.any(counts == 0):
            raise ValueError("feature without observed training support")
        median = np.array([np.median(x[mask[:, j], j]) for j in range(x.shape[1])])
        scale = np.array([
            np.quantile(x[mask[:, j], j], 0.75) - np.quantile(x[mask[:, j], j], 0.25)
            for j in range(x.shape[1])
        ])
        scale[scale < 1e-12] = 1.0
        if not np.isfinite(median).all() or not np.isfinite(scale).all():
            raise ValueError("nonfinite training statistics")
        for array in (median, scale, counts):
            array.setflags(write=False)
        return cls(median, scale, counts)

    def transform(self, values, observed):
        """Return robust standardized values, followed by binary missing flags.

        Missing entries map to zero in standardized space; true observed zeros
        remain distinguishable through the explicit flag. No temporal filling.
        """
        x, mask = _validate(values, observed)
        if x.shape[1] != len(self.median):
            raise ValueError("feature schema width mismatch")
        filled = np.where(mask, x, self.median)
        z = (filled - self.median) / self.scale
        if not np.isfinite(z).all():
            raise ValueError("nonfinite transformed values")
        return np.column_stack((z, (~mask).astype(float)))

    def to_dict(self):
        return {"median": self.median.tolist(), "scale": self.scale.tolist(),
                "fit_observed_count": self.fit_observed_count.tolist(),
                "fit_split": "train", "encoding": "median_iqr_then_missing_flags"}
