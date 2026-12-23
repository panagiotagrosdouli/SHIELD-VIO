import numpy as np
import pytest

pytest.importorskip("scipy")
from scipy.spatial.transform import Rotation
from scripts.crosscheck_tumvi_room1_pose import pose_diagnostics, interpolate


def test_rigid_world_change_leaves_pose_and_relative_errors_zero():
    t=np.arange(100,dtype=np.int64)*20_000_000
    p=np.column_stack((np.sin(np.arange(100)/20),np.cos(np.arange(100)/20),np.arange(100)/100))
    q=Rotation.from_euler("z",(np.arange(100)/100)[:, None]).as_quat()
    transform=Rotation.from_euler("xyz",[.1,.2,.3])
    e=transform.apply(p)+[4,5,6]
    eq=(transform*Rotation.from_quat(q)).as_quat()
    out=pose_diagnostics(t,e,eq,t,p,q,prefix=400_000_000)
    for key in ("global_position_m","suffix_position_m","suffix_orientation_deg","relative_translation_1s_m","relative_rotation_1s_deg"):
        assert out[key]["count"]>0
        assert out[key]["rmse"]<1e-9


def test_no_interpolation_across_reference_gap():
    t=np.array([0,10_000_000,100_000_000,110_000_000])
    p=np.zeros((4,3))
    q=np.tile([0.,0.,0.,1.],(4,1))
    _,_,ids,_=interpolate(t,p,q,np.array([0,5_000_000,50_000_000,100_000_000]))
    assert ids.tolist()==[0,0,-1,1]
