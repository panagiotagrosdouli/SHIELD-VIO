"""Fixed exploratory conditional-hazard pilot, six existing development parents only."""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import numpy as np

from scripts.review_materialized_corpus import assess
from scripts.run_causal_history_risk_pilot import run_matrices
from scripts.run_exploratory_risk_pilot import FEATURES,HORIZONS,RECEIPT_SHA,SEQUENCES,SPLIT
from scripts.audit_horizon_coherence import load_validation
from shield_vio.experiments.split_safe_development import load_development_runs
from shield_vio.failure_detection.discrete_hazard import hazard_targets,cumulative_risk
from shield_vio.failure_detection.horizon_coherence import project_horizon_probabilities


def assemble(root):
    roles=[load_development_runs(root,SPLIT,dataset="euroc",estimator="openvins",
        horizon_seconds=h,expected_sequences=SEQUENCES) for h in HORIZONS]
    result={}
    for role in ("train","calibration","validation"):
        groups=[r[role] for r in roles]
        if any(len(g)!=18 for g in groups):
            raise ValueError("unexpected partition size")
        xs,ys,ms,parents=[],[],[],[]
        for runs in zip(*groups,strict=True):
            r=runs[0]
            key=lambda a:(a.sequence,a.degradation_condition,a.seed,a.root)
            if any(key(a)!=key(r) or not np.array_equal(a.timestamps_ns,r.timestamps_ns)
                   or not np.array_equal(a.features,r.features) for a in runs[1:]):
                raise ValueError("horizon identity mismatch")
            features,observed=run_matrices(r)
            labels=np.column_stack([a.labels for a in runs])
            eligible=np.column_stack([a.eligible_mask for a in runs]) & observed[:,None]
            xs.append(features["RAW"]);ys.append(labels);ms.append(eligible)
            parents.extend([r.sequence]*len(labels))
        result[role]=(np.concatenate(xs),np.concatenate(ys),np.concatenate(ms),np.array(parents))
    return result


def run(root,receipt,archived,output):
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import StandardScaler
    from sklearn.metrics import average_precision_score
    from shield_vio.failure_detection.calibration import PlattCalibrator
    if hashlib.sha256(receipt.read_bytes()).hexdigest()!=RECEIPT_SHA:
        raise ValueError("unexpected corpus receipt")
    review=assess(root,receipt)
    if review["partial_fixture"] or review["distinct_runs"]!=54 or not review["minimum_review_checks_pass"] or review["test_partition_loaded"]:
        raise ValueError("development corpus gate failed")
    data=assemble(root)
    tx,ty,tm,tparents=data["train"];cx,cy,cm,cparents=data["calibration"];vx,vy,vm,vparents=data["validation"]
    parent_sets = [set(p) for p in (tparents, cparents, vparents)]
    if any(parent_sets[i] & parent_sets[j] for i in range(3) for j in range(i+1, 3)):
        raise ValueError("physical sequence leakage across partitions")
    if not all(np.isfinite(x).all() for x in (tx, cx, vx)):
        raise ValueError("nonfinite hazard features")
    tz,tr=hazard_targets(ty,tm);cz,cr=hazard_targets(cy,cm)
    # Fit scaling only on rows with known at-risk training outcomes.
    scaler=StandardScaler().fit(tx[tr.any(axis=1)])
    common=vm.all(axis=1)
    y=vy[common];parents=vparents[common]
    ay,ap,old=load_validation(archived)
    if not np.array_equal(y,ay) or not np.array_equal(parents,ap):
        raise ValueError("archived common evaluation grid differs")
    v=scaler.transform(vx[common])
    raw,cal,models=[],[],[]
    for i,h in enumerate(HORIZONS):
        if len(np.unique(tz[tr[:,i],i]))!=2 or len(np.unique(cz[cr[:,i],i]))!=2:
            raise ValueError(f"both classes required in hazard bin {h}")
        model=LogisticRegression(C=1.,max_iter=1000,solver="lbfgs",random_state=1729)
        model.fit(scaler.transform(tx[tr[:,i]]),tz[tr[:,i],i])
        if model.n_iter_[0]>=1000:
            raise ValueError("hazard fit did not converge")
        calibrator=PlattCalibrator().fit(model.predict_proba(scaler.transform(cx[cr[:,i]]))[:,1],cz[cr[:,i],i])
        p=model.predict_proba(v)[:,1]
        raw.append(p);cal.append(calibrator.predict_proba(p))
        models.append({"horizon":h,"train_at_risk":int(tr[:,i].sum()),"train_events":int(tz[:,i].sum()),
            "cal_at_risk":int(cr[:,i].sum()),"cal_events":int(cz[:,i].sum()),
            "train_positive_parents":len(set(tparents[tz[:,i]])),
            "cal_positive_parents":len(set(cparents[cz[:,i]])),
            "train_positive_window_fraction":float(tz[:,i].sum()/tr[:,i].sum()),
            "cal_positive_window_fraction":float(cz[:,i].sum()/cr[:,i].sum()),
            "coef":model.coef_[0].tolist(),"intercept":float(model.intercept_[0]),"calibration":calibrator.to_dict()})
    predictions={"HAZARD-RAW":cumulative_risk(np.column_stack(raw)),
                 "HAZARD-PLATT":cumulative_risk(np.column_stack(cal)),**old,
                 "GBT-PROJECTED":project_horizon_probabilities(old["GBT-PLATT"])}
    def metrics(p):
        return {"brier":np.mean((p-y)**2,axis=0).tolist(),"mean_brier":float(np.mean((p-y)**2)),
                "ap":[float(average_precision_score(y[:,i],p[:,i])) for i in range(len(HORIZONS))],
                "violating_rows":int(np.any(np.diff(p,axis=1)<-1e-12,axis=1).sum())}
    result={"schema":"EXPLORATORY_DISCRETE_HAZARD_V1","features":list(FEATURES),"horizons_s":list(HORIZONS),
        "rows":len(y),"positive_counts":y.sum(axis=0).tolist(),"physical_validation_parents":len(set(parents)),
        "models":models,"physical_parents_by_role":{role:sorted(p) for role,p in zip(("train","calibration","validation"),parent_sets,strict=True)},
        "positive_counts_are_windows_not_independent_events":True,"scaler":{"mean":scaler.mean_.tolist(),"scale":scaler.scale_.tolist()},
        "validation":{k:metrics(p) for k,p in predictions.items()},
        "covariance_ap":[float(average_precision_score(y[:,i],vx[common,0])) for i in range(len(HORIZONS))],
        "confirmatory":False,"test_partition_loaded":False,"model_selection_authorized":False,
        "claim_boundary":"Post-hoc development pilot, no warning threshold selection; partial horizons contribute only known hazard intervals."}
    output.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    print(json.dumps(result,indent=2,allow_nan=False))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for n in ("root","receipt","archived","output"):
        p.add_argument("--"+n,type=Path,required=True)
    a=p.parse_args()
    run(a.root,a.receipt,a.archived,a.output)
