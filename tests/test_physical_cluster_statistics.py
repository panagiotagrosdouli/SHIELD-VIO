import numpy as np
import pytest

from shield_vio.evaluation.cluster_statistics import paired_physical_cluster_bootstrap as compare


def test_repeated_runs_do_not_inflate_cluster_count_or_weight():
    a = {"r1":1.,"r2":1.,"r3":1.,"r4":0.}
    b = dict.fromkeys(a,0.)
    groups = {"r1":"room1","r2":"room1","r3":"room1","r4":"room2"}
    result = compare(a,b,groups,higher_is_better=True)
    assert result.paired_runs == 4 and result.physical_clusters == 2
    assert result.cluster_sizes == (3,1)
    assert result.mean_difference == .5
    assert result.ci95_low is None and result.ci95_high is None


def test_bootstrap_seed_and_direction():
    a = {i:float(i) for i in range(6)}
    b = {i:v+1 for i,v in a.items()}
    parent = {i:("dataset",i) for i in a}
    r = compare(a,b,parent,higher_is_better=False,n_bootstrap=100,seed=12)
    assert r.ci95_low == r.ci95_high == -1.
    assert r.oriented_effect == 1.
    assert r == compare(a,b,parent,higher_is_better=False,n_bootstrap=100,seed=12)


def test_missing_or_nonfinite_pairs_rejected():
    with pytest.raises(ValueError):
        compare({"x":1.},{},{"x":"a"},higher_is_better=True)
    with pytest.raises(ValueError):
        compare({"x":1.},{"x":0.},{},higher_is_better=True)
    with pytest.raises(ValueError):
        compare({"x":np.nan},{"x":0.},{"x":"a"},higher_is_better=True)
