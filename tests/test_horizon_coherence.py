import numpy as np
import pytest

from shield_vio.failure_detection.horizon_coherence import project_horizon_probabilities as project


def test_pooled_blocks_and_idempotence():
    p = np.array([[.4,.2,.1,.9,.8], [.1,.2,.3,.4,.5]])
    q = project(p)
    np.testing.assert_allclose(q[0], [7/30]*3 + [.85,.85])
    np.testing.assert_array_equal(q[1],p[1])
    np.testing.assert_array_equal(project(q),q)
    assert np.all(np.diff(q,axis=1)>=0)
    assert np.all((q>=0)&(q<=1))


def test_projection_cannot_increase_joint_squared_loss_for_nested_binary_labels():
    rng = np.random.default_rng(20261217)
    p = rng.random((100,5))
    q = project(p)
    for onset in range(6):
        y = (np.arange(5)>=onset).astype(float)
        assert np.all(np.sum((q-y)**2,axis=1)<=np.sum((p-y)**2,axis=1)+1e-12)


def test_rows_independent_and_invalid_scores_rejected():
    p = np.array([[.7,.1,.9],[.1,.2,.3]])
    np.testing.assert_array_equal(project(p)[0],project(p[0]))
    for x in ([.1,np.nan],[.1,1.1],[-.1,.2],[.4],.5):
        with pytest.raises(ValueError):
            project(x)
