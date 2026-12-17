import numpy as np
from scripts.audit_tumvi_native_warning import evaluate


def test_missing_values_break_dwell():
    t=np.arange(501,dtype=np.int64)*50_000_000
    x=np.tile([0.,4.,1.],(len(t),1))
    ok=np.ones_like(x,dtype=bool)
    x[350:361,0]=.8
    ok[354,0]=False
    assert evaluate(t,x,ok)["majority_rejection"]==[18_000_000_000]
    x[370:381,2]=0
    assert evaluate(t,x,ok)["msckf_no_update"]==[19_000_000_000]


def test_no_update_not_imputed_from_missing():
    t=np.arange(501,dtype=np.int64)*50_000_000
    x=np.zeros((len(t),3))
    ok=np.zeros_like(x,dtype=bool)
    assert evaluate(t,x,ok)=={"majority_rejection":[],"msckf_no_update":[]}
