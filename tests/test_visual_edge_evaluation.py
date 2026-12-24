"""Synthetic regression tests for the offline visual edge diagnostic."""
import csv
import importlib.util
from pathlib import Path

import numpy as np
import pytest
from scipy.spatial.transform import Rotation

_spec = importlib.util.spec_from_file_location(
    "evaluate_euroc_visual_edges",
    Path(__file__).resolve().parents[1] / "scripts" / "evaluate_euroc_visual_edges.py",
)
assert _spec is not None and _spec.loader is not None
_module = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_module)
evaluate = _module.evaluate


def test_relative_edges_use_previous_body_frame(tmp_path: Path) -> None:
    gt = tmp_path / "gt.csv"
    edges = tmp_path / "edges.csv"
    q = Rotation.from_euler("z", 90, degrees=True).as_quat()
    with gt.open("w", newline="") as stream:
        writer = csv.writer(stream)
        for i in range(3):
            writer.writerow([i * 10_000_000, i, 0, 0, q[3], *q[:3]])
    transform = np.eye(4)
    transform[1, 3] = -1
    with edges.open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["previous_timestamp_ns", "current_timestamp_ns", "status",
                         *[f"t{i}{j}" for i in range(4) for j in range(4)]])
        writer.writerow([5_000_000, 15_000_000, "accepted", *transform.ravel()])
        writer.writerow([15_000_000, 20_000_000, "missing", *[""] * 16])
        writer.writerow([20_000_000, 30_000_000, "accepted", *transform.ravel()])
    report = evaluate(edges, gt)
    assert report["translation_rmse_m"] == pytest.approx(0, abs=1e-12)
    assert report["rotation_rmse_deg"] == pytest.approx(0, abs=1e-12)
    assert report["missing_edges"] == 1
    assert report["unmatched_accepted_edges"] == 1
    assert report["evaluated_fraction"] == pytest.approx(1 / 3)


def test_accumulated_drift_resets_at_missing_edge(tmp_path: Path) -> None:
    gt = tmp_path / "gt.csv"
    edges = tmp_path / "edges.csv"
    with gt.open("w", newline="") as stream:
        writer = csv.writer(stream)
        for i in range(5):
            writer.writerow([i * 10_000_000, i, 0, 0, 1, 0, 0, 0])
    transform = np.eye(4)
    transform[0, 3] = 1.1
    with edges.open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["previous_timestamp_ns", "current_timestamp_ns", "status",
                         *[f"t{i}{j}" for i in range(4) for j in range(4)]])
        for i in range(4):
            status = "missing" if i == 2 else "accepted"
            values = [""] * 16 if i == 2 else transform.ravel()
            writer.writerow([i * 10_000_000, (i + 1) * 10_000_000, status, *values])
    report = evaluate(edges, gt)
    assert report["contiguous_segment_count"] == 2
    first, second = report["contiguous_segments"]
    assert first["edges"] == 2
    assert first["endpoint_translation_error_m"] == pytest.approx(0.2)
    assert second["edges"] == 1
    assert second["endpoint_translation_error_m"] == pytest.approx(0.1)
    assert report["translation_rmse_m"] == pytest.approx(0.1)


def test_signed_rotation_residual_preserves_axis_and_sign(tmp_path: Path) -> None:
    gt = tmp_path / "gt.csv"
    edges = tmp_path / "edges.csv"
    with gt.open("w", newline="") as stream:
        writer = csv.writer(stream)
        for i in range(3):
            writer.writerow([i * 10_000_000, 0, 0, 0, 1, 0, 0, 0])
    with edges.open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["previous_timestamp_ns", "current_timestamp_ns", "status",
                         *[f"t{i}{j}" for i in range(4) for j in range(4)]])
        for i, angle in enumerate([-2.0, 1.0]):
            transform = np.eye(4)
            transform[:3, :3] = Rotation.from_euler("z", angle, degrees=True).as_matrix()
            writer.writerow([i * 10_000_000, (i + 1) * 10_000_000, "accepted", *transform.ravel()])
    report = evaluate(edges, gt)
    assert report["rotation_residual_mean_deg_xyz"] == pytest.approx([0, 0, -0.5])
    assert report["rotation_residual_rmse_deg_xyz"] == pytest.approx([0, 0, np.sqrt(2.5)])
