import numpy as np
import pytest

from shield_vio.evaluation.reference_support import continuous_reference_support, coverage_receipt


def test_gap_censors_queries_and_future_windows():
    base = 1_520_000_000_000_000_000
    ref = base + np.array([0,10,20,100,110,120],dtype=np.int64)
    query = base + np.array([0,5,20,21,99,100,110,120,121],dtype=np.int64)
    ids, masks, intervals = continuous_reference_support(ref,query,max_gap_ns=10,horizons_ns=[10,20])
    assert ids.tolist() == [0,0,0,-1,-1,1,1,1,-1]
    assert masks[10].tolist() == [True,True,False,False,False,True,True,False,False]
    assert masks[20].tolist() == [True,False,False,False,False,True,False,False,False]
    assert (intervals-base).tolist() == [[0,20],[100,120]]


def test_endpoint_is_point_supported_but_not_future_supported():
    r = coverage_receipt([100,110,120],[90,100,120,130],max_gap_ns=10,horizons_ns=[10])
    assert r["point_supported_count"] == 2
    assert r["horizon_supported_counts"] == {"10":1}


@pytest.mark.parametrize("ref,query,gap", [
    ([1,1],[1],1), ([2,1],[1],1), ([1.,2.],[1],1),
    ([1,2],[-1],1), ([1,2],[1,1],1), ([1,2],[1],0)])
def test_invalid_clock_rejected(ref,query,gap):
    with pytest.raises(ValueError):
        continuous_reference_support(ref,query,max_gap_ns=gap)
