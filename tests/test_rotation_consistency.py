import cv2
import numpy as np
import pytest
from shield_vio.health.rotation_consistency import gyro_camera_rotation,rotation_disagreement_rad_s


def test_frame_direction_and_extrinsics():
    t=np.arange(101,dtype=np.int64)*5_000_000
    w=np.tile([0.,0.,.2],(len(t),1))
    r=cv2.Rodrigues(np.array([.4,-.3,.1]))[0]
    g=gyro_camera_rotation(t,w,0,250_000_000,r)
    expected=r@cv2.Rodrigues(np.array([0.,0.,-.05]))[0]@r.T
    np.testing.assert_allclose(g,expected,atol=1e-10)
    assert rotation_disagreement_rad_s(expected,g,.25)<1e-6
    assert rotation_disagreement_rad_s(np.eye(3),g,.25)==pytest.approx(.2)


def test_prefix_and_missing_support():
    t=np.arange(101,dtype=np.int64)*5_000_000
    w=np.tile([.1,.2,.3],(len(t),1))
    a=gyro_camera_rotation(t,w,10_000_000,248_000_000,np.eye(3))
    b=gyro_camera_rotation(t[:50],w[:50],10_000_000,248_000_000,np.eye(3))
    np.testing.assert_array_equal(a,b)
    keep=np.ones(len(t),bool);keep[20:25]=False
    assert gyro_camera_rotation(t[keep],w[keep],10_000_000,248_000_000,np.eye(3)) is None
