import numpy as np
from shield_vio.ros2.live_openvins_adapter import (apply_planar_alignment,
                                                   angular_velocity,
                                                   planar_alignment)


def test_causal_body_angular_velocity():
    first = [0.,0.,0.,1.]
    second = [0.,0.,np.sin(.05),np.cos(.05)]
    assert np.allclose(angular_velocity(first,second,.1),[0,0,1.])
    assert np.allclose(angular_velocity(first,[-v for v in second],.1),[0,0,1.])
    assert np.allclose(angular_velocity(first,second,0),0)


def test_planar_alignment_preserves_held_pose_without_truth():
    previous = (2.0, -1.0, .4)
    fresh = (-7.0, 3.0, -1.2)
    alignment = planar_alignment(previous, fresh)
    aligned = apply_planar_alignment(alignment, fresh)
    assert np.allclose(aligned, previous)
