"""Generate OpenVINS live ROS 2 configuration from nominal Gazebo rig and upstream template."""
import argparse
import json
import re
from pathlib import Path
import math
import xml.etree.ElementTree as ET

from scripts.prepare_gazebo_openvins_replay import OPTICAL_TO_IMU, configure
import numpy as np


def build(world, template, output):
    link = ET.parse(world).getroot().find("world/model[@name='shield_lab_robot']/link[@name='base']")
    rig = {}
    for side in ("left", "right"):
        sensor = link.find(f"sensor[@name='{side}_camera']")
        pose = np.fromstring(sensor.findtext("pose"), sep=" ")
        width = int(sensor.findtext("camera/image/width"))
        height = int(sensor.findtext("camera/image/height"))
        if (width, height) != (320, 240) or not np.allclose(pose[3:], 0):
            raise ValueError("unexpected nominal camera")
        fx = width / (2 * math.tan(float(sensor.findtext("camera/horizontal_fov")) / 2))
        t = np.eye(4)
        t[:3, :3] = OPTICAL_TO_IMU
        t[:3, 3] = pose[:3]
        rig[side] = {"T_imu_cam": t.tolist(), "intrinsics": [fx, fx, width / 2, height / 2]}
    output.mkdir(parents=True, exist_ok=False)
    (output / "replay_input.json").write_text(json.dumps({"nominal_rig": rig}))
    configure(template, output)
    for filename, replacements in (
        ("kalibr_imucam_chain.yaml", {"/cam0/image_raw": "/mission/left/image_rect",
                                     "/cam1/image_raw": "/mission/right/image_rect"}),
        ("kalibr_imu_chain.yaml", {"/imu0": "/mission/imu"}),
    ):
        p = output / "config" / filename
        text = p.read_text()
        for old, new in replacements.items():
            text = text.replace(old, new)
        p.write_text(text)
    p = output / "config/estimator_config.yaml"
    text = p.read_text()
    text = re.sub(r"(?m)^init_dyn_use:.*$", "init_dyn_use: true", text)
    p.write_text(text)
    # Existing configure() hashes precede topic edits; refresh the actual live config hashes.
    from scripts.prepare_gazebo_openvins_replay import sha
    (output / "config_hashes.json").write_text(json.dumps(
        {p.name: sha(p) for p in sorted((output / "config").iterdir())}, indent=2))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("world", "template", "output"):
        p.add_argument("--" + name, type=Path, required=True)
    a = p.parse_args()
    build(a.world, a.template, a.output)
