import io
import numpy as np
import pytest

from scripts.audit_mh01_common_support import common_positions, read_rows, score
from shield_vio.evaluation.euroc import TimestampedTrajectory


def test_exact_common_support():
    t = np.arange(6, dtype=np.int64) * 1000000000
    p = np.column_stack((t * 1e-9, (t * 1e-9)**2, np.zeros(6)))
    a = dict(zip(t, p))
    b = dict(zip(t[1:], p[1:] + 3))
    common, pos = common_positions({"a": a, "b": b})
    assert np.array_equal(common, t[1:])
    assert len(pos["a"]) == 5
    report = score({"a": a, "b": b}, TimestampedTrajectory(t * 1e-9, p))
    assert report["common_associated_samples"] == 5
    assert report["metrics"]["b"]["ate_rmse_m"] < 1e-10


def test_duplicate_time_rejected():
    with pytest.raises(ValueError):
        read_rows(io.StringIO("frame_timestamp_ns,px,py,pz\n1,0,0,0\n1,1,1,1\n"))
