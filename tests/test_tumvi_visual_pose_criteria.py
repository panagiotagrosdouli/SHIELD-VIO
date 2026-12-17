import numpy as np
from scripts.audit_tumvi_visual_pose_criteria import summarize_criterion


def test_persistence_never_bridges_missing_support():
    t=np.arange(21,dtype=np.int64)*50_000_000
    x=np.ones(21)*2
    seg=np.ones(21,dtype=int)
    r=summarize_criterion(t,x,seg,1.,.5)
    assert r["span_count"]==1
    assert r["confirmed_exceedance_spans"][0]["confirmed_onset_ns"]==500_000_000
    assert r["confirmed_exceedance_spans"][0]["end_censored_by_support_boundary"]
    x[10]=np.nan
    r=summarize_criterion(t,x,seg,1.,.5)
    assert r["span_count"]==0 and r["unsupported_rows"]==1


def test_reference_segment_change_breaks_persistence():
    t=np.arange(20,dtype=np.int64)*50_000_000
    x=np.ones(20)*2
    seg=np.repeat([1,2],10)
    r=summarize_criterion(t,x,seg,1.,.5)
    assert r["span_count"]==0 and r["threshold_exceeding_rows"]==20


def test_strict_threshold_and_clear_end():
    t=np.arange(13,dtype=np.int64)*50_000_000
    x=np.r_[np.ones(12)*2,1.]
    r=summarize_criterion(t,x,np.ones(13),1.,.5)
    assert r["span_count"]==1
    assert not r["confirmed_exceedance_spans"][0]["end_censored_by_support_boundary"]
