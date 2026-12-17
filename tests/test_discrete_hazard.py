import numpy as np
import pytest
from shield_vio.failure_detection.discrete_hazard import hazard_targets,cumulative_risk


def test_event_and_censoring():
    y=np.array([[0,1,1,1],[0,0,0,1],[0,0,0,0]],dtype=bool)
    m=np.array([[1,1,1,1],[1,0,1,1],[1,1,0,0]],dtype=bool)
    z,r=hazard_targets(y,m)
    assert r.tolist()==[[True,True,False,False],[True,False,False,False],[True,True,False,False]]
    assert z.sum()==1 and z[0,1]


def test_coherent_probability_and_invalid_inputs():
    np.testing.assert_allclose(cumulative_risk([.2,.3,.5]),[.2,.44,.72])
    assert np.all(np.diff(cumulative_risk(np.random.default_rng(1).random((100,5))),axis=1)>=0)
    with pytest.raises(ValueError):
        cumulative_risk([.2,np.nan])
    with pytest.raises(ValueError):
        hazard_targets(np.array([[True,False]]),np.ones((1,2),dtype=bool))
