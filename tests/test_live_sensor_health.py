import numpy as np
import pytest

from shield_vio.ros2.live_sensor_health import blackout, sensor_health


def test_reactive_health_from_actual_values_not_condition():
    im = np.tile([0,255], (20,20)).astype(np.uint8)
    a = [0,0,9.8]
    assert sensor_health(im,im,a)[:3] == (0.,1.,1.)
    bad = blackout(im,4_000_000_000,True)
    assert sensor_health(bad,im,a)[:3] == (1.,0.,1.)
    assert np.array_equal(blackout(im,7_000_000_000,True),im)
    assert np.array_equal(blackout(im,5_000_000_000,False),im)
    with pytest.raises(ValueError):
        sensor_health(im,im,[0,0,np.nan])
