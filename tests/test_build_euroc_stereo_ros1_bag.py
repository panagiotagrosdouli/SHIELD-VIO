from pathlib import Path
import csv
import zipfile

import numpy as np
import pytest
from PIL import Image

from scripts.acquire_euroc_development import _selected_asl_members
from scripts.build_euroc_stereo_ros1_bag import build_bag


def test_stereo_subset_does_not_change_default_selection(tmp_path: Path):
    path = tmp_path / "source.zip"
    with zipfile.ZipFile(path, "w") as archive:
        for name in ("cam0/data.csv", "cam1/data.csv", "imu0/data.csv",
                     "cam0/data/1.png", "cam1/data/1.png",
                     "state_groundtruth_estimate0/data.csv"):
            archive.writestr("MH_02_easy/mav0/" + name, "fixture")
    with zipfile.ZipFile(path) as archive:
        mono = {name for _, name in _selected_asl_members(archive, "MH_02_easy")}
        stereo = {name for _, name in _selected_asl_members(archive, "MH_02_easy", stereo=True)}
    assert stereo - mono == {"mav0/cam1/data.csv", "mav0/cam1/data/1.png"}
    assert len(mono) == 3


def test_reconstructed_bag_keeps_pixels_imu_and_timestamps(tmp_path: Path):
    pytest.importorskip("rosbags")
    from rosbags.rosbag1 import Reader
    from rosbags.typesys import Stores, get_typestore

    root = tmp_path / "sequence"
    for camera in ("cam0", "cam1"):
        folder = root / "mav0" / camera
        (folder / "data").mkdir(parents=True)
        with (folder / "data.csv").open("w", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(["#timestamp", "filename"])
            for i in (1, 2):
                writer.writerow([i * 1_000_000_000, f"{i}.png"])
                Image.fromarray(np.full((3, 4), i + int(camera[-1]), dtype=np.uint8)).save(
                    folder / "data" / f"{i}.png"
                )
    imu = root / "mav0/imu0"
    imu.mkdir()
    with (imu / "data.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["#timestamp", "gx", "gy", "gz", "ax", "ay", "az"])
        writer.writerows([[1_000_000_000, 1, 2, 3, 4, 5, 6],
                          [2_000_000_000, 0, 0, 0, 0, 0, 9]])
    destination = tmp_path / "sensor.bag"
    receipt = build_bag(root, destination)
    assert receipt["camera_pairs"] == 2
    assert receipt["ground_truth_in_bag"] is False
    store = get_typestore(Stores.ROS1_NOETIC)
    with Reader(destination) as reader:
        rows = [(c.topic, t, store.deserialize_ros1(raw, c.msgtype)) for c, t, raw in reader.messages()]
    assert len(rows) == 6
    assert {row[0] for row in rows} == {"/imu0", "/cam0/image_raw", "/cam1/image_raw"}
    for topic, stamp, msg in rows:
        assert msg.header.stamp.sec * 1_000_000_000 + msg.header.stamp.nanosec == stamp
        if topic == "/imu0" and stamp == 1_000_000_000:
            assert msg.angular_velocity.x == 1.
            assert msg.linear_acceleration.z == 6.
        elif topic.startswith("/cam"):
            assert msg.encoding == "mono8"
            assert np.all(msg.data == stamp // 1_000_000_000 + int(topic[4]))


def test_v102_only_registered_terminal_frame_can_be_omitted():
    from types import SimpleNamespace
    from scripts.build_euroc_stereo_ros1_bag import pair_frames, V102_SUBSET, V102_UNPAIRED_NS
    a = [SimpleNamespace(timestamp_ns=V102_UNPAIRED_NS - (1710-i)*50_000_000)
         for i in range(1710)]
    b = a + [SimpleNamespace(timestamp_ns=V102_UNPAIRED_NS)]
    receipt = {"sequence": "V1_02_medium", "split": "calibration", "confirmatory": False,
               "source": {"kind": "huggingface_aggregate_zip_range",
                          "subset_sha256": V102_SUBSET, "expected_subset_sha256": V102_SUBSET}}
    l, r, audit = pair_frames(a, b, receipt)
    assert l == r == a
    assert audit["omitted_cam1_ns"] == [V102_UNPAIRED_NS]
    for bad in ({}, dict(receipt, sequence="V2_02_medium"), dict(receipt, confirmatory=True),
                dict(receipt, source={}), dict(receipt, split="test")):
        with pytest.raises(ValueError):
            pair_frames(a, b, bad)
    with pytest.raises(ValueError):
        pair_frames(a, b[:100] + b[101:] + [SimpleNamespace(timestamp_ns=V102_UNPAIRED_NS+1)], receipt)
    assert pair_frames(a, a, {})[2]["policy"] == "exact"
