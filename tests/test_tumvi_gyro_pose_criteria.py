from types import SimpleNamespace
import numpy as np
import pytest
from scripts.audit_tumvi_gyro_pose_criteria import paired_raw
from scripts.evaluate_tumvi_blackout_pair import START, STOP


def state(t,x):
    return SimpleNamespace(timestamp_camera_ns=t,position=np.array([x,0.,0.]),
        orientation_wxyz=np.array([1.,0.,0.,0.]),velocity=np.zeros(3),
        gyro_bias=np.zeros(3),accel_bias=np.zeros(3),variances=np.ones(15))


def test_raw_difference_and_pre_fault_gate():
    times=[START-50_000_000,START+50_000_000,STOP+50_000_000,STOP+6_000_000_000]
    a=[state(t,0.) for t in times]
    b=[state(t+1000,x) for t,x in zip(times,[0.,1.,2.,3.])]
    r=paired_raw(a,b)
    assert r["pre_fault_equal_rows"]==1
    assert r["phases"]["later"]["position_difference_m"]["rmse"]==3.
    b[0].position[0]=1.
    with pytest.raises(ValueError,match="pre-fault state"):
        paired_raw(a,b)


def test_missing_pair_rejected():
    a=[state(START-50_000_000,0.),state(START+50_000_000,0.)]
    with pytest.raises(ValueError,match="incomplete"):
        paired_raw(a,a[:1])


def test_registered_room_provenance():
    from scripts.audit_tumvi_gyro_pose_criteria import room_spec
    assert room_spec("room1")["changed"]==1594
    assert room_spec("room2")["changed"]==1595
    assert room_spec("room2")["states"]==2777
    with pytest.raises(ValueError):
        room_spec("room5")
