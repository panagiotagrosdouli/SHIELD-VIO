import numpy as np
from PIL import Image

from scripts.prepare_gazebo_fault_pairs import expected_change, inject, START_NS, END_NS


def test_half_open_interval_and_sensor_specificity():
    assert not expected_change("blackout", "/cam0/image_raw", START_NS - 1)
    assert expected_change("blackout", "/cam0/image_raw", START_NS)
    assert not expected_change("blackout", "/cam0/image_raw", END_NS)
    assert not expected_change("blackout", "/imu0", START_NS + 1)
    assert not expected_change("imu_bias_drift", "/imu0", START_NS)
    assert expected_change("imu_bias_drift", "/imu0", START_NS + 1)
    assert not expected_change("imu_bias_drift", "/cam1/image_raw", START_NS + 1)


def test_blackout_preserves_frames_outside_interval(tmp_path):
    origin = 50_000_000
    for cam in ("cam0", "cam1"):
        d = tmp_path / "mav0" / cam / "data"
        d.mkdir(parents=True)
        for t in (START_NS-1, START_NS, END_NS):
            Image.new("L", (4, 3), 100).save(d / f"{origin+t}.png")
    inject(tmp_path, "blackout", origin)
    for cam in ("cam0", "cam1"):
        d = tmp_path / "mav0" / cam / "data"
        for t in (START_NS-1, START_NS, END_NS):
            with Image.open(d / f"{origin+t}.png") as im:
                assert np.all(np.asarray(im) == (0 if t == START_NS else 100))
