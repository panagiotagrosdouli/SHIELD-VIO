import csv
import hashlib
import json

import pytest

from shield_vio.ros2.reference_path import load_reference


def fixture(tmp_path):
    d = tmp_path / "evaluation_only"
    d.mkdir()
    p = d / "model_pose.csv"
    with p.open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["timestamp_ns", "px", "py", "pz", "qw", "qx", "qy", "qz"])
        writer.writerows([[i*20_000_000, i*0.1, 0, 0, 1, 0, 0, 0] for i in range(5)])
    manifest = {"schema": "SHIELD_VIO_GAZEBO_MOVING_STEREO_IMU_V1",
                "hardware": False, "ground_truth_evaluation_only": True,
                "reference_source": "Gazebo model pose, not wheel odometry",
                "sha256": {"evaluation_only/model_pose.csv": hashlib.sha256(p.read_bytes()).hexdigest()},
                "exact_pair_timestamps_ns": [20_000_000, 60_000_000],
                "reference_path_length_m": 0.2}
    (tmp_path / "capture_manifest.json").write_text(json.dumps(manifest))
    return p


def test_reference_is_exact_and_clipped(tmp_path):
    fixture(tmp_path)
    poses, distance = load_reference(tmp_path)
    assert [t for t, _ in poses] == [20_000_000, 40_000_000, 60_000_000]
    assert distance == pytest.approx(0.2)


def test_tampered_reference_is_rejected(tmp_path):
    p = fixture(tmp_path)
    p.write_text(p.read_text() + "\n")
    with pytest.raises(ValueError, match="hash mismatch"):
        load_reference(tmp_path)
