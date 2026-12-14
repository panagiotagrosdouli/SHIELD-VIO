import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
import pytest

from scripts.build_gazebo_sensor_world import add_world_sensors
from shield_vio.ros2.sensor_capture import decode_image, exact_pairs


def test_world_contains_stereo_and_imu(tmp_path):
    p = tmp_path / "sensors.sdf"
    add_world_sensors(Path("assets/simulation/shield_lab_robot.sdf"), p)
    root = ET.parse(p).getroot()
    sensors = root.findall(".//sensor")
    assert [s.attrib["type"] for s in sensors] == ["camera", "camera", "imu"]
    assert [s.findtext("update_rate") for s in sensors] == ["20", "20", "200"]
    assert float(sensors[0].findtext("pose").split()[1]) - float(sensors[1].findtext("pose").split()[1]) == 0.12


def test_exact_pairing_and_imu_brackets():
    pairs, imu = exact_pairs([10, 20, 30, 40], [10, 21, 30, 40], list(range(5, 46, 5)), count=3)
    assert pairs.tolist() == [10, 30, 40]
    assert imu[0] < pairs[0] and imu[-1] > pairs[-1]
    with pytest.raises(ValueError):
        exact_pairs([10, 20], [11, 21], [0, 15, 30], count=2)
    with pytest.raises(ValueError):
        exact_pairs([10, 10], [10, 20], [0, 15, 30], count=2)


def test_image_stride_and_encoding():
    image = decode_image(bytes([1, 2, 3, 4, 5, 6, 99, 99]), 2, 1, 8, "bgr8")
    np.testing.assert_array_equal(image, [[[3, 2, 1], [6, 5, 4]]])
    with pytest.raises(ValueError):
        decode_image(bytes([1]), 2, 1, 6, "rgb8")
