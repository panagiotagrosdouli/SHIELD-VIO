import numpy as np
import pytest

from scripts.audit_stereo_diversity_timing import timing_counts


def test_timing_checks_strict_pre_episode_horizon_and_tail():
    origin = 1_400_000_000_000_000_000
    t = origin + np.arange(20, 81, dtype=np.int64)*1_000_000_000
    e = t >= origin + 35_000_000_000
    assert not timing_counts(t,e,origin,30,10,5,5)["timing_pass"]
    assert not timing_counts(t,e,origin,40,10,5,5)["timing_pass"]
    good = timing_counts(t,e,origin,41,10,5,5)
    assert good["pre_episode_eligible"] == 1
    assert good["timing_pass"]
    assert not timing_counts(t,e,origin,65,15,2,5)["timing_pass"]
    with pytest.raises(ValueError):
        timing_counts(t[::-1],e,origin,41,10,5,5)
