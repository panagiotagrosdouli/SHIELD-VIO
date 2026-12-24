"""Synthetic checks for recorded timestamp association."""
import importlib.util
from pathlib import Path

import pytest

_spec = importlib.util.spec_from_file_location(
    "audit_euroc_timestamps",
    Path(__file__).resolve().parents[1] / "scripts" / "audit_euroc_timestamps.py",
)
assert _spec is not None and _spec.loader is not None
_module = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_module)


def test_timestamp_audit_uses_only_prior_imu(tmp_path: Path) -> None:
    for sensor, times in {
        "cam0": [10, 20, 30],
        "cam1": [11, 19, 42],
        "imu0": [9, 12, 19, 21, 29, 31],
    }.items():
        folder = tmp_path / "mav0" / sensor
        folder.mkdir(parents=True)
        (folder / "data.csv").write_text(
            "#timestamp\n" + "".join(f"{t * 1_000_000},0\n" for t in times)
        )
    result = _module.audit(tmp_path)
    assert result["imu_latest_offset"]["mean_ms"] == pytest.approx(-1)
    assert result["imu_latest_offset"]["future_fraction"] == 0
    assert result["stereo_nearest_offset"]["future_fraction"] == pytest.approx(1 / 3)
    assert result["stereo_nearest_offset"]["max_abs_ms"] == pytest.approx(11)
    assert result["stereo_outside_10ms"] == 1


def test_timestamp_audit_rejects_duplicate_times(tmp_path: Path) -> None:
    path = tmp_path / "data.csv"
    path.write_text("100,0\n100,0\n")
    with pytest.raises(ValueError, match="strictly increasing"):
        _module.timestamps(path)
