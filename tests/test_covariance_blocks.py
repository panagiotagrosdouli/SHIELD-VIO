import numpy as np
import pytest
from shield_vio.health.covariance_blocks import covariance_block_traces, relative_block_traces


def test_block_order_and_shape():
    x=np.arange(1.,16.)
    np.testing.assert_array_equal(covariance_block_traces(x),[6,15,24,33,42])
    assert covariance_block_traces(np.tile(x,(2,1))).shape==(2,5)


def test_same_unit_ratios_invariant_to_unit_changes():
    a=np.array([1.,2.,3.,4.,5.])
    b=np.array([2.,3.,4.,5.,6.])
    scale=np.array([180.**2/np.pi**2,100.**2,100.**2,180.**2/np.pi**2,100.**2])
    np.testing.assert_allclose(relative_block_traces(a,b),relative_block_traces(a*scale,b*scale))
    assert not np.isclose(a.sum()/b.sum(),(a*scale).sum()/(b*scale).sum())


def test_unobservable_and_invalid_rejected():
    with pytest.raises(ValueError):
        relative_block_traces(np.ones(5),np.zeros(5))
    with pytest.raises(ValueError):
        covariance_block_traces(np.r_[np.ones(14),np.nan])
    with pytest.raises(ValueError):
        covariance_block_traces(-np.ones(15))
