import numpy as np
from shield_vio.ros2.live_openvins_adapter import angular_velocity


def test_causal_body_angular_velocity():
    first = [0.,0.,0.,1.]
    second = [0.,0.,np.sin(.05),np.cos(.05)]
    assert np.allclose(angular_velocity(first,second,.1),[0,0,1.])
    assert np.allclose(angular_velocity(first,[-v for v in second],.1),[0,0,1.])
    assert np.allclose(angular_velocity(first,second,0),0)
