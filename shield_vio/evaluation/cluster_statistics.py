"""Exploratory paired inference with physical trajectory as the resampling unit."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Hashable, Mapping

import numpy as np


@dataclass(frozen=True)
class PhysicalClusterResult:
    paired_runs: int
    physical_clusters: int
    cluster_sizes: tuple[int, ...]
    method_a_mean: float
    method_b_mean: float
    mean_difference: float
    oriented_effect: float
    ci95_low: float | None
    ci95_high: float | None
    interval_status: str
    bootstrap_iterations: int
    seed: int


def paired_physical_cluster_bootstrap(
    method_a: Mapping[Hashable, float],
    method_b: Mapping[Hashable, float],
    parent_by_run: Mapping[Hashable, Hashable],
    *,
    higher_is_better: bool,
    n_bootstrap: int = 10000,
    seed: int = 0,
    min_clusters_for_interval: int = 5,
) -> PhysicalClusterResult:
    """Equal-parent-weight paired contrast, with strict run and parent identity.

    Average paired run metrics within each physical parent before resampling
    parents. This defines a macro-average of per-run scalar metrics, not pooled
    AP, or an estimator of a balanced condition factorial if coverage differs.
    No unpaired or nonfinite metrics are silently dropped. The small-cluster
    gate is an exploratory reporting guard, not a power calculation.
    """
    if not isinstance(n_bootstrap, int) or n_bootstrap < 1:
        raise ValueError("positive integer bootstrap iteration count required")
    if not isinstance(min_clusters_for_interval, int) or min_clusters_for_interval < 2:
        raise ValueError("interval requires at least two clusters")
    keys = set(method_a)
    if not keys or keys != set(method_b) or keys != set(parent_by_run):
        raise ValueError("exact paired run and parent identity required")
    groups = {}
    for key in sorted(keys, key=repr):
        parent = parent_by_run[key]
        if parent is None or parent == "":
            raise ValueError("missing physical parent identity")
        a, b = float(method_a[key]), float(method_b[key])
        if not np.isfinite([a,b]).all():
            raise ValueError("nonfinite paired metric")
        groups.setdefault(parent, []).append((a,b))
    parents = sorted(groups, key=repr)
    means = np.array([np.mean(groups[p], axis=0) for p in parents])
    differences = means[:,0] - means[:,1]
    effect = float(differences.mean())
    count = len(parents)
    lo = hi = None
    iterations = 0
    status = "insufficient_physical_clusters"
    if count >= min_clusters_for_interval:
        rng = np.random.default_rng(seed)
        draws = rng.integers(0,count,size=(n_bootstrap,count))
        lo,hi = map(float,np.percentile(differences[draws].mean(axis=1),[2.5,97.5]))
        iterations = n_bootstrap
        status = "exploratory_percentile_interval"
    return PhysicalClusterResult(len(keys),count,tuple(len(groups[p]) for p in parents),
        float(means[:,0].mean()),float(means[:,1].mean()),effect,
        effect if higher_is_better else -effect,lo,hi,status,iterations,seed)
