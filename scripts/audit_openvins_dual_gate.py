"""Distinguish stereo completeness from exact estimator noninterference."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
from scripts.audit_openvins_telemetry import audit, parse


def dual_gate(root, output):
    # Strict parsing remains mandatory as a diagnostic; only this exact
    # documented completeness rejection may enter the partial-camera path.
    log=root/"instrumented/replay.log"
    try:
        with log.open() as stream:
            parse(stream,allow_partial_camera=False)
    except ValueError as exc:
        if str(exc)!="incomplete stereo tracking telemetry":
            raise
        complete=False
    else:
        complete=True
    # Always execute the full byte-exact noninterference gate and all
    # remaining consistency checks. Partial camera counts are never zeros.
    audit(root,output,allow_partial_camera=not complete)
    report=json.loads((output/"telemetry_audit.json").read_text())
    result={"strict_stereo_completeness_passed":complete,
            "strict_stereo_rejection":None if complete else "incomplete stereo tracking telemetry",
            "exact_noninterference_passed":report["baseline_export_exact_match"],
            "partial_camera_mode":not complete,"camera_missing_counts":report.get("camera_missing_counts",{"0":0,"1":0}),
            "training_authorized":False,"test_partition_loaded":False,
            "claim_boundary":"Partial observability is not complete stereo telemetry."}
    (output/"dual_gate.json").write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps(result,indent=2))
    return result


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    dual_gate(a.root,a.output)
