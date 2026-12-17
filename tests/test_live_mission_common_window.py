import numpy as np

from scripts.audit_live_mission_common_window import summarize


def test_clip_end_and_exclude_gaps_and_missing():
    r = summarize([(0,.1,1.,.2,True,.2), (.1,.2,.1,.0,True,.2),
                   (.2,.6,1.,.1,True,.1), (.6,.7,np.nan,0.,True,.1),
                   (.9,1.1,2.,.4,True,.8)],1.)
    assert np.isclose(r["supported_s"],.3)
    assert np.isclose(r["unsafe_command_s"],.2)
    assert np.isclose(r["unsafe_command_low_score_s"],.1)
    assert np.isclose(r["unsupported_s"],.7)


def test_no_support_is_not_zero_error():
    assert summarize([],1.)["time_weighted_rmse_m"] is None
