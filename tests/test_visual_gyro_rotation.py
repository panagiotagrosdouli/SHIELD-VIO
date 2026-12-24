"""Synthetic matched rotation integration regression."""
import csv
import importlib.util
from pathlib import Path

import numpy as np
import pytest
from scipy.spatial.transform import Rotation

_spec = importlib.util.spec_from_file_location(
    "audit_visual_gyro_rotation",
    Path(__file__).resolve().parents[1] / "scripts" / "audit_visual_gyro_rotation.py",
)
assert _spec is not None and _spec.loader is not None
_module = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_module)


def test_midpoint_exact_for_linear_fixed_axis_rate(tmp_path: Path) -> None:
    imu = tmp_path / "imu.csv"
    edges = tmp_path / "edges.csv"
    imu.write_text("#timestamp,wx,wy,wz\n0,0,0,0\n10000000,0,0,2\n")
    transform = np.eye(4)
    transform[:3, :3] = Rotation.from_rotvec([0, 0, 0.01]).as_matrix()
    with edges.open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["previous_timestamp_ns", "current_timestamp_ns", "status",
                         *[f"t{i}{j}" for i in range(4) for j in range(4)]])
        writer.writerow([0, 10_000_000, "accepted", *transform.ravel()])
    report = _module.audit(edges, imu)
    assert report["matched_edges"] == 1
    assert report["rotation_rmse_deg"] == pytest.approx(np.degrees(0.01))
    assert report["midpoint_rotation_rmse_deg"] == pytest.approx(0, abs=1e-12)
