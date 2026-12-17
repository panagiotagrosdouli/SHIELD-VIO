import numpy as np
from scripts.evaluate_tumvi_visual_common_grid import common_grid, TOLERANCE_NS
from scripts.evaluate_tumvi_blackout_pair import START


def test_export_quantization_and_common_support():
    t=START+np.arange(4,dtype=np.int64)*50_000_000+20_000
    def arm(stamp, support):
        return stamp,np.arange(4)*.1,np.ones(4),np.array(support,dtype=bool),3
    arms={"nominal":arm(t,[1,1,1,1]),"blackout":arm(t+9_000,[1,1,0,1]),"dim":arm(t-10_000,[1,0,1,1])}
    r=common_grid(arms,TOLERANCE_NS)
    assert r["joint_matched_rows"]==4 and r["joint_supported_suffix"]==2
    assert r["phases"]["during_fault"]["arms"]["dim"]["position_m"]["count"]==2
    assert common_grid(arms,5000)["joint_matched_rows"]==0


def test_phase_crossing_not_counted():
    t=np.array([START-1000,START+50_000_000])
    a=(t,np.ones(2),np.ones(2),np.ones(2,bool),3)
    b=(t+2000,np.ones(2),np.ones(2),np.ones(2,bool),3)
    r=common_grid({"nominal":a,"dim":b},TOLERANCE_NS)
    assert r["phase_boundary_excluded"]==1 and r["joint_supported_suffix"]==1


def test_four_arm_intersection_excludes_one_missing_arm():
    t=START+np.arange(4,dtype=np.int64)*50_000_000+20_000
    def arm(mask):
        return t,np.ones(4),np.ones(4),np.array(mask,dtype=bool),3
    r=common_grid({"nominal":arm([1,1,1,1]),"blackout":arm([1,0,1,1]),"dim":arm([1,1,0,1]),"blur":arm([1,1,1,0])},TOLERANCE_NS)
    assert r["joint_matched_rows"]==4 and r["joint_supported_suffix"]==1
