import numpy as np
import pytest
from scripts.perturb_tumvi_gyro_bag import gyro_step, CONDITIONS, ROOMS
from scripts.perturb_tumvi_visual_bag import START_NS, STOP_NS


@pytest.mark.parametrize("condition",CONDITIONS)
@pytest.mark.parametrize("sequence",ROOMS)
def test_step_is_z_only_and_exact_episode(condition,sequence):
    origin=ROOMS[sequence][0]
    x=np.array([.3,-.4,.5])
    for t in (origin+START_NS-1,origin+STOP_NS):
        y,active=gyro_step(x,t,condition,origin)
        assert not active and np.array_equal(x,y)
    y,active=gyro_step(x,origin+START_NS,condition,origin)
    assert active
    np.testing.assert_allclose(y-x,[0.,0.,CONDITIONS[condition]],atol=1e-14)
    np.testing.assert_array_equal(x,[.3,-.4,.5])


def test_nonfinite_and_unknown_rejected():
    with pytest.raises(ValueError):
        gyro_step([1.,2.,np.nan],START_NS,"gyro_step_low",0)
    with pytest.raises(ValueError):
        gyro_step([1.,2.,3.],START_NS,"unregistered",0)
