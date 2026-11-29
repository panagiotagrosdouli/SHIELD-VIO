from __future__ import annotations

import csv
from pathlib import Path

import numpy as np
import pytest

from scripts.rewrite_euroc_imu_bag import rewrite_bag


def test_rewrite_bag_preserves_non_imu_messages_and_both_clocks(tmp_path: Path):
    pytest.importorskip("rosbags")
    from rosbags.rosbag1 import Reader, Writer
    from rosbags.typesys import Stores, get_typestore

    store = get_typestore(Stores.ROS1_NOETIC)
    types = store.types
    time = types["builtin_interfaces/msg/Time"]
    header = types["std_msgs/msg/Header"]
    vector = types["geometry_msgs/msg/Vector3"]
    quaternion = types["geometry_msgs/msg/Quaternion"]
    imu = types["sensor_msgs/msg/Imu"]
    string = types["std_msgs/msg/String"]
    covariance = np.zeros(9, dtype=np.float64)
    source = tmp_path / "source.bag"
    output = tmp_path / "output.bag"
    sequence = tmp_path / "MH_01_easy"
    csv_path = sequence / "mav0/imu0/data.csv"
    csv_path.parent.mkdir(parents=True)
    with csv_path.open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["#timestamp", "gx", "gy", "gz", "ax", "ay", "az"])
        writer.writerows([[1_000_000_000, 1, 2, 3, 4, 5, 6],
                          [2_000_000_000, 0, 0, 0, 0, 0, 9]])
    with Writer(source) as writer:
        conn = writer.add_connection("/imu0", "sensor_msgs/msg/Imu", typestore=store)
        other = writer.add_connection("/other", "std_msgs/msg/String", typestore=store)
        for i in (1, 2):
            msg = imu(header(i, time(i, 0), "imu"), quaternion(0., 0., 0., 1.),
                      covariance, vector(0., 0., 0.), covariance,
                      vector(0., 0., 9.), covariance)
            writer.write(conn, i * 1_000_000_000 + 100, store.serialize_ros1(msg, conn.msgtype))
        writer.write(other, 3_000_000_000, store.serialize_ros1(string("untouched"), other.msgtype))
    receipt = rewrite_bag(source, output, sequence)
    assert receipt["changed_messages"] == 1
    assert receipt["imu_samples"] == 2
    with Reader(source) as reader:
        original = [(c.topic, t, bytes(raw)) for c, t, raw in reader.messages()]
    with Reader(output) as reader:
        result = [(c.topic, t, bytes(raw)) for c, t, raw in reader.messages()]
    assert [(topic, t) for topic, t, _ in result] == [(topic, t) for topic, t, _ in original]
    assert result[1:] == original[1:]
    message = store.deserialize_ros1(result[0][2], "sensor_msgs/msg/Imu")
    assert message.header.stamp.sec == 1
    assert message.angular_velocity.x == 1.0
    assert message.linear_acceleration.z == 6.0
