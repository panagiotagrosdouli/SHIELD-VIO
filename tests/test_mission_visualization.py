from pathlib import Path

import numpy as np

from shield_vio.ros2.mission_visualization import visuals


def test_chassis_geometry_matches_sdf_in_imu_frame():
    parts = visuals(Path("assets/simulation/shield_lab_robot.sdf"))
    assert len(parts) == 4
    kind, dims, xyz, _, _ = parts[0]
    assert kind == "box"
    assert np.allclose(dims, [.34,.24,.1])
    assert np.allclose(xyz, [0,0,0])
    wheels = [p for p in parts if p[0] == "cylinder"]
    assert len(wheels) == 2
    assert np.allclose(sorted(p[2][1] for p in wheels), [-.145,.145])
    assert np.allclose(wheels[0][2][2], -.055)
