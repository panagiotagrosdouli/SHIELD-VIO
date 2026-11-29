from __future__ import annotations

import numpy as np
import pytest

from shield_vio.datasets.euroc import ImuSample, read_imu_samples
from shield_vio.datasets.euroc_degradation import materialize_degraded_sequence, perturb_imu_stream
from shield_vio.simulation.degradation import DegradationSpec


def _samples():
    origin = 1_400_000_000_000_000_000
    return origin, [
        ImuSample(origin + i * 100_000_000, (origin + i * 100_000_000) * 1e-9,
                  np.ones(3), np.ones(3) * 9.81)
        for i in range(10)
    ]


def test_seeded_noise_preserves_timestamps_and_clean_intervals():
    origin, samples = _samples()
    spec = DegradationSpec("imu_noise", 0.2, 0.3, 0.8, 12)
    a, receipt = perturb_imu_stream(samples, spec, origin_ns=origin)
    b, _ = perturb_imu_stream(samples, spec, origin_ns=origin)
    assert receipt["perturbed_samples"] == 3
    assert not receipt["confirmatory"]
    assert [s.timestamp_ns for s in a] == [s.timestamp_ns for s in samples]
    for i, (x, y, original) in enumerate(zip(a, b, samples)):
        np.testing.assert_array_equal(x.linear_acceleration_m_s2, y.linear_acceleration_m_s2)
        if i in (2, 3, 4):
            assert not np.array_equal(x.linear_acceleration_m_s2, original.linear_acceleration_m_s2)
        else:
            np.testing.assert_array_equal(x.linear_acceleration_m_s2, original.linear_acceleration_m_s2)
        np.testing.assert_array_equal(original.linear_acceleration_m_s2, np.ones(3) * 9.81)


def test_zero_severity_is_clean_and_dropout_not_supported():
    origin, samples = _samples()
    clean, receipt = perturb_imu_stream(
        samples, DegradationSpec("imu_noise", 0.2, 0.3, 0), origin_ns=origin
    )
    assert receipt["perturbed_samples"] == 0
    for x, y in zip(clean, samples):
        np.testing.assert_array_equal(x.angular_velocity_rad_s, y.angular_velocity_rad_s)
    with pytest.raises(ValueError, match="unsupported"):
        perturb_imu_stream(samples, DegradationSpec("packet_dropout", 0.2, 0.3, 1), origin_ns=origin)


def test_materialization_preserves_source_and_non_imu_files(tmp_path):
    origin, samples = _samples()
    source = tmp_path / "original"
    imu = source / "mav0/imu0/data.csv"
    imu.parent.mkdir(parents=True)
    imu.write_text(
        "#timestamp,gx,gy,gz,ax,ay,az\n"
        + "".join(f"{x.timestamp_ns},1,1,1,9.81,9.81,9.81\n" for x in samples)
    )
    camera = source / "mav0/cam0/data.csv"
    camera.parent.mkdir()
    camera.write_text("unchanged camera metadata\n")
    original = imu.read_bytes()
    destination = tmp_path / "degraded"
    receipt = materialize_degraded_sequence(
        source, destination, DegradationSpec("imu_noise", 0.2, 0.3, 0.8, 12)
    )
    assert imu.read_bytes() == original
    assert (destination / "mav0/cam0/data.csv").read_bytes() == camera.read_bytes()
    assert receipt["origin_ns"] == origin
    assert receipt["source_imu_sha256"] != receipt["output_imu_sha256"]
    assert [s.timestamp_ns for s in read_imu_samples(destination)] == [
        s.timestamp_ns for s in samples
    ]
    assert (destination / "degradation_receipt.json").is_file()
    with pytest.raises(ValueError, match="destination"):
        materialize_degraded_sequence(
            source, destination, DegradationSpec("imu_noise", 0.2, 0.3, 0.8)
        )
