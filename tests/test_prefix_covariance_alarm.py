import numpy as np
import pytest
from shield_vio.health.prefix_covariance_alarm import alarms


def test_prefix_causality_and_dwell():
    t=np.arange(501,dtype=np.int64)*50_000_000
    v=np.ones((len(t),15))
    v[350:,6:9]*=10.
    result=alarms(t,v)
    assert result["velocity"]==[17_750_000_000]
    assert result["max_block"]==[17_750_000_000]
    assert alarms(t[:400],v[:400])==result
    v[450:]*=100
    assert alarms(t,v)["velocity"][0]==result["velocity"][0]


def test_gaps_break_dwell_and_prefix_cannot_be_missing():
    t=np.arange(401,dtype=np.int64)*50_000_000
    v=np.ones((len(t),15))
    v[350:356,6:9]*=10.
    t[353:]+=100_000_000
    assert alarms(t,v)["velocity"]==[]
    with pytest.raises(ValueError):
        alarms(t[100:200],v[100:200])
