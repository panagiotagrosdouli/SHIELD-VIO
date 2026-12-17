import numpy as np
import pytest
from scripts.evaluate_tumvi_blackout_pair import pairs,compare,START,STOP


def test_camera_pairing_tolerates_submicrosecond_roundoff_not_missing_frames():
    a=np.array([100_000,200_000,300_000])
    b=np.array([100_256,300_256])
    i,j=pairs(a,b)
    assert i.tolist()==[0,2] and j.tolist()==[0,1]


def test_common_support_and_phase_boundaries():
    t=np.array([START-1,START,STOP,STOP+5_000_000_000])
    e=np.array([.1,.2,.3,.4])
    a=(t,e,np.ones(4),np.array([1,1,1,1],bool),3)
    b=(t,e*2,np.ones(4),np.array([1,0,1,1],bool),3)
    r=compare(a,b)
    assert r["joint_supported_suffix"]==3
    assert r["phases"]["during_fault"]["blackout_position_m"]["rmse"] is None
    assert r["phases"]["post_fault_0_5s"]["blackout_position_m"]["rmse"]==pytest.approx(.6)
