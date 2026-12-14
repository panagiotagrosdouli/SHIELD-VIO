from pathlib import Path

import numpy as np

from scripts.build_gazebo_moving_world import build
from shield_vio.ros2.gazebo_stereo_bridge import projection, rig_from_world


def test_generated_world_metric_rig(tmp_path):
    world = tmp_path / "world.sdf"
    build(Path("assets/simulation/shield_lab_robot.sdf"), world)
    poses, baseline = rig_from_world(world)
    assert np.allclose(poses[0], [.18, .06, .24])
    assert np.isclose(baseline, .12)
    p = projection([200., 0., 160., 0., 200., 120., 0., 0., 1.], baseline)
    assert np.isclose(p[3], -24.)
