import numpy as np
import pytest

from scripts.evaluate_tumvi_room1_openvins import associate, evaluate, parse_reference, HEADER


def test_gap_and_epoch_safe_linear_interpolation():
    base = 1_520_000_000_000_000_000
    t = base + np.array([0,10,20,100,110])
    p = np.column_stack((np.arange(5.),np.zeros((5,2))))
    q = base + np.array([0,5,20,21,99,100,110,111])
    out,ids = associate(t,p,q,max_gap_ns=10)
    assert ids.tolist() == [0,0,0,-1,-1,1,1,-1]
    assert out[1,0] == .5
    assert np.isnan(out[[3,4,7]]).all()


def test_metric_alignment_has_no_scale_fit():
    t = np.arange(4,dtype=np.int64)*10
    p = np.array([[0.,0.,0.],[1.,0.,0.],[1.,1.,0.],[0.,1.,0.]])
    assert evaluate(t,p+7,t,p)["ate_rmse_m"] < 1e-12
    assert evaluate(t,p*2,t,p)["ate_rmse_m"] > .5


def test_strict_reference_schema():
    raw = (",".join(HEADER)+"\n1,0,0,0,1,0,0,0\n2,1,0,0,1,0,0,0\n3,1,1,0,1,0,0,0\n").encode()
    assert parse_reference(raw)[0].tolist() == [1,2,3]
    with pytest.raises(ValueError):
        parse_reference(raw.replace(b"1,0,0,0,1,0,0,0",b"1,0,0,0,0,0,0,0"))
