import numpy as np
import pytest
from scripts.perturb_tumvi_visual_bag import transform_pixels, START_NS, STOP_NS, KINDS


@pytest.mark.parametrize("kind",KINDS)
def test_episode_boundaries_and_no_mutation(kind):
    p=np.indices((512,512)).sum(axis=0).astype(np.uint8)
    original=p.copy()
    for t in (START_NS-1,STOP_NS):
        x,on=transform_pixels(p,t,kind,origin=0)
        assert not on and np.array_equal(x,p)
    x,on=transform_pixels(p,START_NS,kind,origin=0)
    assert on and not np.array_equal(x,p)
    assert x.dtype==np.uint8 and x.shape==p.shape
    assert np.array_equal(p,original)
    y,_=transform_pixels(p,START_NS,kind,origin=0)
    assert np.array_equal(x,y)


def test_blackout_and_dim_values():
    p=np.full((512,512),255,dtype=np.uint8)
    assert transform_pixels(p,START_NS,"blackout",origin=0)[0].max()==0
    assert transform_pixels(p,START_NS,"dim",origin=0)[0].max()==31
    with pytest.raises(ValueError):
        transform_pixels(p,START_NS,"unknown",origin=0)
