"""Materialize verified canonical development runs into the existing predictor loader layout.

Read-only with respect to source artifacts. Never fits or authorizes fitting.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from pathlib import Path

from scripts.audit_diversity_matrix import inspect, items, HORIZONS
from scripts.resolve_stereo_episode import resolve
from scripts.review_combined_development_corpus import compare_clean
from scripts.audit_development_targets import audit_runs
from shield_vio.datasets.splits import load_paper_split
from shield_vio.experiments.split_safe_development import load_canonical_prediction_run, load_development_runs

SPLIT = Path("configs/paper/public_dataset_splits.yaml")
FAILURE = Path("configs/paper/failure_primary_v3.yaml")
PARTIAL = (("MH_02_easy", "noise_low_early"), ("MH_02_easy", "noise_medium_late"))
FILES = ("canonical_manifest.json", "manifest.json", "prediction_dataset.csv",
         "prediction_targets.csv", "failure_events.csv")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(source, sequence, episode_id, *, clean=False):
    selected = resolve(sequence, episode_id)
    condition = "clean" if clean else selected["condition"]
    seed = 0 if clean else selected["episode"]["seed"]
    m = json.loads((source / "manifest.json").read_text())
    c = json.loads((source / "canonical_manifest.json").read_text())
    if (c.get("schema_version") != "SHIELD_VIO_PUBLIC_CANONICAL_V2"
            or m.get("failure_definition_id") != "SHIELD_VIO_FAILURE_V3"
            or m.get("failure_config_sha256") != sha(FAILURE)
            or m.get("confirmatory") is not False
            or m.get("test_partition_loaded") is not False
            or m.get("evidence_level") != "PUBLIC_DATASET_DEVELOPMENT"
            or (m["dataset"], m["sequence"], m["estimator"], m["split"],
                m["degradation_condition"], m["seed"]) !=
               ("euroc", sequence, "openvins", selected["split"], condition, seed)):
        raise ValueError("unexpected canonical development run")
    for h in HORIZONS:
        run = load_canonical_prediction_run(
            source, paper_split=load_paper_split(SPLIT), requested_split=selected["split"],
            horizon_seconds=h, expected_dataset="euroc", expected_sequence=sequence,
            expected_estimator="openvins")
        if (run.degradation_condition, run.seed) != (condition, seed):
            raise ValueError("loader identity mismatch")
    return m, run.feature_names


def copy_run(source, output, sequence, episode_id, *, clean=False):
    m, schema = load(source, sequence, episode_id, clean=clean)
    dest = output / sequence / m["degradation_condition"] / f"seed_{m['seed']}" / "canonical"
    dest.mkdir(parents=True, exist_ok=False)
    hashes = {}
    for name in FILES:
        shutil.copyfile(source / name, dest / name)
        hashes[name] = sha(dest / name)
        if hashes[name] != sha(source / name):
            raise ValueError("copy checksum mismatch")
    return {"sequence": sequence, "split": m["split"], "condition": m["degradation_condition"],
            "seed": m["seed"], "relative_path": str(dest.relative_to(output)),
            "sha256": hashes}, schema


def prepare(baseline, expanded, output, *, partial=False):
    if output.exists():
        raise ValueError("output must be a new directory")
    design = PARTIAL if partial else tuple((r["sequence"], r["episode_id"]) for r in items())
    expected = {f"openvins-stereo-{s}-{e}" for s, e in design}
    if {p.name for p in expanded.iterdir()} != expected:
        raise ValueError("expanded corpus does not match exact expected episode set")
    sequences = sorted({s for s, _ in design})
    if {p.name for p in baseline.iterdir()} != {f"openvins-stereo-{s}" for s in sequences}:
        raise ValueError("baseline corpus does not match exact expected sequences")
    output.mkdir(parents=True)
    records, mismatches = [], []
    ordered_schema = None

    def add(source, sequence, episode, *, clean=False):
        nonlocal ordered_schema
        record, schema = copy_run(source, output, sequence, episode, clean=clean)
        if ordered_schema is not None and schema != ordered_schema:
            raise ValueError("ordered feature schema mismatch")
        ordered_schema = schema
        records.append(record)

    clean_refs = {}
    for sequence in sequences:
        base = baseline / f"openvins-stereo-{sequence}"
        clean, noise = (base / k / "canonical_v3" for k in ("clean", "noise"))
        add(clean, sequence, "legacy_noise", clean=True)
        add(noise, sequence, "legacy_noise")
        clean_refs[sequence] = audit_runs([clean])["runs"][0]
    for sequence, episode in design:
        base = expanded / f"openvins-stereo-{sequence}-{episode}"
        candidate = inspect(base, sequence, episode)
        clean = next(r for r in candidate["paired_targets"]["runs"] if r["key"][3] == "clean")
        if not compare_clean(clean_refs[sequence], clean):
            mismatches.append({"sequence": sequence, "episode_id": episode})
        add(base / "noise" / "canonical_v3", sequence, episode)
    expected_count = 2 * len(sequences) + len(design)
    if len(records) != expected_count:
        raise ValueError("unexpected canonical run count")
    if not partial:
        for h in HORIZONS:
            runs = load_development_runs(
                output, SPLIT, dataset="euroc", estimator="openvins",
                horizon_seconds=h, expected_sequences=tuple(sequences),
            )
            if set(runs) != {"train", "calibration", "validation"} or any(
                    len(rs) != 18 for rs in runs.values()):
                raise ValueError("combined loader partition count mismatch")
    return {"schema_version": "SHIELD_VIO_PREDICTOR_CORPUS_RECEIPT_V1",
            "partial_fixture": partial, "distinct_runs": len(records),
            "source_sequences": sequences, "ordered_feature_schema": list(ordered_schema),
            "runs": records, "clean_target_summary_mismatches": mismatches,
            "complete_expected_corpus": not partial and len(records) == 54,
            "training_authorized": False, "confirmatory": False, "test_partition_loaded": False,
            "claim_boundary": "Canonical copy and loader validation only; clean count agreement is not feature equality. No training."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("baseline", "expanded", "output", "receipt"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--partial", action="store_true")
    args = parser.parse_args()
    report = prepare(args.baseline, args.expanded, args.output, partial=args.partial)
    args.receipt.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({k: v for k, v in report.items() if k not in ("runs", "ordered_feature_schema")}, indent=2))
    if report["clean_target_summary_mismatches"]:
        raise SystemExit("clean target summaries require review")


if __name__ == "__main__":
    main()
