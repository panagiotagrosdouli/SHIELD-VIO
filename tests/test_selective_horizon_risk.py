import numpy as np
import pytest
from scripts.audit_selective_horizon_risk import disagreement_acceptance, summarize


def test_gate_is_label_free_and_abstention_not_a_negative():
    p=np.array([[.1,.2,.3,.4,.5],[.1,.2,.3,.4,.5]])
    q=p.copy()
    q[1,-1]=.9
    y=np.array([[False,False,False,True,True],[False,False,True,True,True]])
    assert disagreement_acceptance(p,q,.25).tolist()==[True,False]
    r=summarize(p,q,y,np.array(["a","b"]))["fixed_disagreement_limits"]["0.25"]
    assert r["coverage"]==.5 and r["positive_coverage"]==0.
    assert r["abstained"]["positives"]==1


def test_empty_acceptance_has_no_fake_brier():
    p=np.zeros((2,5));q=np.ones((2,5))
    y=np.ones((2,5),dtype=bool)
    r=summarize(p,q,y,np.array(["a","b"]))["fixed_disagreement_limits"]["0.1"]
    assert r["accepted"]["GBT_brier"] is None
    with pytest.raises(ValueError):
        disagreement_acceptance(p,q,np.nan)
