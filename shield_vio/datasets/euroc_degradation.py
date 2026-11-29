"""Development-only EuRoC IMU perturbation, retaining the original time axis."""
from __future__ import annotations

import csv
from dataclasses import replace
import hashlib
import json
import math
from pathlib import Path
import shutil
import tempfile
from typing import Sequence

from shield_vio.datasets.euroc import ImuSample, read_imu_samples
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


def _sha256(path: Path) -> str:
    with path.open("rb") as stream:
        digest = hashlib.sha256()
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def materialize_degraded_sequence(
    source: str | Path, destination: str | Path, spec: DegradationSpec
) -> dict:
    """Create a separate portable EuRoC tree, with only the IMU CSV changed.

    Both replay and feature extraction must receive the resulting sequence root.
    The source tree is never edited. The episode origin is the first IMU sample.
    """
    source = Path(source).resolve()
    destination = Path(destination).resolve()
    if destination.exists() or destination.is_relative_to(source):
        raise ValueError("destination must be new and outside the source sequence")
    samples = read_imu_samples(source)
    perturbed, receipt = perturb_imu_stream(samples, spec, origin_ns=samples[0].timestamp_ns)
    original_csv = source / "mav0/imu0/data.csv"
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent) as temporary:
        staging = Path(temporary) / "sequence"
        shutil.copytree(source / "mav0", staging / "mav0")
        imu_csv = staging / "mav0/imu0/data.csv"
        if receipt["perturbed_samples"]:
            with imu_csv.open("w", encoding="utf-8", newline="") as stream:
                writer = csv.writer(stream)
                writer.writerow(["#timestamp [ns]", "w_RS_S_x [rad s^-1]",
                                 "w_RS_S_y [rad s^-1]", "w_RS_S_z [rad s^-1]",
                                 "a_RS_S_x [m s^-2]", "a_RS_S_y [m s^-2]",
                                 "a_RS_S_z [m s^-2]"])
                for sample in perturbed:
                    writer.writerow([sample.timestamp_ns, *sample.angular_velocity_rad_s,
                                     *sample.linear_acceleration_m_s2])
        receipt.update({
            "source_sequence": source.name,
            "source_imu_sha256": _sha256(original_csv),
            "output_imu_sha256": _sha256(imu_csv),
            "episode_clock": "seconds_since_first_imu_sample",
        })
        (staging / "degradation_receipt.json").write_text(
            json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
        staging.rename(destination)
    return receipt
