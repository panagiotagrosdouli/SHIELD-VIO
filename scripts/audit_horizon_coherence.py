"""Post-hoc common-support audit of archived validation predictions; no training."""
from __future__ import annotations

import argparse
from contextlib import ExitStack
import hashlib
import io
import json
from pathlib import Path
from zipfile import ZipFile

import numpy as np

from shield_vio.failure_detection.horizon_coherence import project_horizon_probabilities

SOURCE_SHA = "f9d59f43a907ef65c09465ff02dfae87ec446a75d8c7bfb1f9e2f100261b858f"
HORIZONS = ("0.5","1","2","3","5")
MODELS = ("LOG-PLATT","GBT-PLATT")
PARENTS = {"V2_01_easy","V2_02_medium"}


def load_validation(path):
    if hashlib.sha256(path.read_bytes()).hexdigest()!=SOURCE_SHA:
        raise ValueError("unexpected archived fixed-tree artifact")
    ys, parents = [], []
    predictions = {k:[] for k in MODELS}
    with ZipFile(path) as z, ExitStack() as stack:
        ids = [json.loads(z.read(h+"s_identities.json")) for h in HORIZONS]
        if len(ids[0])!=18 or any(i!=ids[0] for i in ids[1:]) or {i["sequence"] for i in ids[0]}!=PARENTS:
            raise ValueError("unexpected validation identity set")
        if len({(i["sequence"],i["condition"],i["seed"]) for i in ids[0]})!=18:
            raise ValueError("duplicate run identity")
        arrays = [stack.enter_context(np.load(io.BytesIO(z.read(h+"s_predictions.npz")),allow_pickle=False)) for h in HORIZONS]
        for i,ident in enumerate(ids[0]):
            prefix=f"run_{i}_"
            t=arrays[0][prefix+"timestamp_ns"]
            if t.dtype.kind not in "iu" or np.any(t[1:]<=t[:-1]) or any(not np.array_equal(t,a[prefix+"timestamp_ns"]) for a in arrays[1:]):
                raise ValueError("timestamp grids differ")
            keys=("eligible","common_observed","labels")
            if any(a[prefix+k].shape!=t.shape or a[prefix+k].dtype!=np.bool_ for a in arrays for k in keys):
                raise ValueError("invalid masks or labels")
            mask=np.logical_and.reduce([a[prefix+"eligible"] & a[prefix+"common_observed"] for a in arrays])
            y=np.column_stack([a[prefix+"labels"] for a in arrays])[mask]
            ys.append(y)
            parents.extend([ident["sequence"]]*int(mask.sum()))
            for k in MODELS:
                if any(a[prefix+k].shape!=t.shape for a in arrays):
                    raise ValueError("probability grid mismatch")
                predictions[k].append(np.column_stack([a[prefix+k] for a in arrays])[mask])
    y=np.concatenate(ys)
    parents=np.array(parents)
    if not len(y) or np.any(np.diff(y.astype(int),axis=1)<0):
        raise ValueError("non-nested labels on common support")
    return y, parents, {k:np.concatenate(v) for k,v in predictions.items()}


def audit(path):
    from sklearn.metrics import average_precision_score
    y, parents, predictions = load_validation(path)
    result={"source_sha256":SOURCE_SHA,"horizons_s":[float(h) for h in HORIZONS],
            "validation_runs":18,"physical_parents":2,"common_rows":len(y),
            "positive_counts":y.sum(axis=0).tolist(),"nested_label_violations":0,
            "confirmatory":False,"training_authorized":False,"test_partition_loaded":False,
            "thresholds_changed":False,"models":{}}
    for k in MODELS:
        p=predictions[k]
        q=project_horizon_probabilities(p)
        violation=np.any(np.diff(p,axis=1)<-1e-12,axis=1)
        if np.any(np.diff(q,axis=1)<-1e-12) or np.any(np.sum((q-y)**2-(p-y)**2,axis=1)>1e-12):
            raise ValueError("projection invariant violated")
        result["models"][k]={"violating_rows_before":int(violation.sum()),
            "violating_fraction_before":float(violation.mean()),"violating_rows_after":0,
            "brier_before":np.mean((p-y)**2,axis=0).tolist(),
            "brier_after":np.mean((q-y)**2,axis=0).tolist(),
            "mean_brier_before":float(np.mean((p-y)**2)),
            "mean_brier_after":float(np.mean((q-y)**2)),
            "ap_before":[float(average_precision_score(y[:,i],p[:,i])) for i in range(len(HORIZONS))],
            "ap_after":[float(average_precision_score(y[:,i],q[:,i])) for i in range(len(HORIZONS))],
            "max_absolute_probability_change":float(np.max(abs(q-p))),
            "by_parent":{s:{"rows":int((parents==s).sum()),"violating_fraction_before":float(violation[parents==s].mean())} for s in sorted(PARENTS)}}
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    a=parser.parse_args()
    result=audit(a.source)
    a.output.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    print(json.dumps(result,indent=2,allow_nan=False))


if __name__=="__main__":
    main()
