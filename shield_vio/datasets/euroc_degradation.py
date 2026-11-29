"""Development-only EuRoC IMU perturbation, retaining the original time axis."""
from __future__ import annotations

from dataclasses import replace
import math
from typing import Sequence

from shield_vio.datasets.euroc import ImuSample
from shield_vio.simulation.degradation import DegradationSpec, degrade_imu

SUPPORTED_IMU_KINDS = frozenset({"imu_noise", "bias_drift", "scale_factor", "axis_failure"})


def perturb_imu_stream(
    samples: Sequence[ImuSample], spec: DegradationSpec, *, origin_ns: int
) -> tuple[list[ImuSample], dict]:
    """Perturb measured values only; keep timestamps and sample count unchanged.

    Packet removal and camera corruption are deliberately not supported here.
    The episode clock is relative to an explicit integer nanosecond origin.
    The receipt is experimental metadata, not a predictor input or failure label.
    """
    if spec.kind not in SUPPORTED_IMU_KINDS:
        raise ValueError("unsupported development IMU degradation")
    if not all(math.isfinite(v) for v in (spec.start_s, spec.duration_s, spec.severity)):
        raise ValueError("degradation parameters must be finite")
    if spec.seed < 0 or not samples:
        raise ValueError("non-negative seed and nonempty stream required")
    if any(b.timestamp_ns <= a.timestamp_ns for a, b in zip(samples, samples[1:])):
        raise ValueError("IMU timestamps must strictly increase")
    output = []
    active_count = 0
    for sample in samples:
        elapsed = (sample.timestamp_ns - origin_ns) * 1e-9
        if not spec.active(elapsed) or spec.severity == 0:
            output.append(sample)
            continue
        a, g, valid = degrade_imu(
            sample.linear_acceleration_m_s2, sample.angular_velocity_rad_s, elapsed, spec
        )
        if not valid:
            raise RuntimeError("unexpected packet removal")
        output.append(replace(sample, linear_acceleration_m_s2=a, angular_velocity_rad_s=g))
        active_count += 1
    if not active_count and spec.severity > 0:
        raise ValueError("degradation episode does not overlap IMU samples")
    return output, {
        "evidence_level": "PUBLIC_DATASET_DEVELOPMENT",
        "confirmatory": False,
        "origin_ns": origin_ns,
        "episode": spec.manifest(),
        "perturbed_samples": active_count,
        "total_samples": len(samples),
        "timestamps_preserved": True,
        "predictor_input": False,
    }
