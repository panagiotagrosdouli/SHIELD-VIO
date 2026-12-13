"""Verify the MH01 clean timing artifact before planning degraded replay; no replay or fitting."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import tempfile
from pathlib import Path
from zipfile import ZipFile

from scripts.audit_mh01_clean_timing import assess, episodes
from scripts.resolve_stereo_episode import resolve

REQUIRED = (
    "mh01_stereo_source_preflight.json",
    "mh01_timing.json",
    "clean/canonical_v3/manifest.json",
    "clean/canonical_v3/canonical_manifest.json",
    "clean/canonical_v3/prediction_dataset.csv",
    "clean/canonical_v3/prediction_targets.csv",
    "clean/canonical_v3/failure_events.csv",
)
MAX_MEMBER_BYTES = 100 * 1024 * 1024
REPOSITORY = "panagiotagrosdouli/SHIELD-VIO"
CLEAN_RUN_ID = 49150041847
CLEAN_HEAD = "5f95fd5ecfccb71084fa20f631cbca88fa4283d1"
CLEAN_BRANCH = "research/mh01-clean-timing-audit"
CLEAN_WORKFLOW = ".github/workflows/mh01-clean-timing.yml"
CLEAN_ATTEMPT = 1


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_provenance(run, listing, artifact_id, expected_sha256):
    """Match the exact successful clean replay and artifact before reading bytes."""
    if (
        run.get("id") != CLEAN_RUN_ID
        or run.get("head_sha") != CLEAN_HEAD
        or run.get("head_branch") != CLEAN_BRANCH
        or run.get("path") != CLEAN_WORKFLOW
        or run.get("event") != "pull_request"
        or run.get("run_attempt") != CLEAN_ATTEMPT
        or run.get("repository", {}).get("full_name") != REPOSITORY
        or run.get("head_repository", {}).get("full_name") != REPOSITORY
        or run.get("status") != "completed"
        or run.get("conclusion") != "success"
    ):
        raise ValueError("pinned successful clean workflow required")
    if not re.fullmatch(r"[a-f0-9]{64}", expected_sha256):
        raise ValueError("invalid expected ZIP digest")
    matches = [
        a for a in listing.get("artifacts", [])
        if a.get("name") == "mh01-clean-timing"
    ]
    if len(matches) != 1:
        raise ValueError("exactly one clean timing artifact required")
    artifact = matches[0]
    linked = artifact.get("workflow_run") or {}
    if (
        artifact.get("id") != artifact_id
        or artifact.get("expired") is not False
        or artifact.get("digest") != "sha256:" + expected_sha256
        or linked.get("id") != CLEAN_RUN_ID
        or linked.get("head_sha") != CLEAN_HEAD
        or linked.get("head_branch") != CLEAN_BRANCH
        or linked.get("repository_id") != run.get("repository", {}).get("id")
        or linked.get("head_repository_id") != run.get("head_repository", {}).get("id")
        or not run.get("repository", {}).get("id")
        or not run.get("head_repository", {}).get("id")
    ):
        raise ValueError("clean timing artifact provenance mismatch")
    return {"run_id": CLEAN_RUN_ID, "run_attempt": CLEAN_ATTEMPT,
            "head_sha": CLEAN_HEAD, "artifact_id": artifact_id,
            "workflow_path": CLEAN_WORKFLOW, "zip_sha256": expected_sha256}


def verified_extract(path, expected_sha256, root):
    if not re.fullmatch(r"[a-f0-9]{64}", expected_sha256) or digest(path) != expected_sha256:
        raise ValueError("timing artifact ZIP digest mismatch")
    with ZipFile(path) as archive:
        names = archive.namelist()
        for name in REQUIRED:
            if names.count(name) != 1:
                raise ValueError(f"missing or duplicate timing artifact member: {name}")
            info = archive.getinfo(name)
            if info.file_size > MAX_MEMBER_BYTES:
                raise ValueError("oversized timing artifact member")
            target = root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(archive.read(info))


def extension_plan(report, recomputed):
    if report != recomputed:
        raise ValueError("archived timing report differs from independently recomputed report")
    if (report.get("sequence") != "MH_01_easy" or report.get("split") != "train"
            or report.get("timing_passed") != 8 or report.get("timing_blocked") != 0
            or any(report.get(k) is not False for k in (
                "confirmatory", "training_authorized", "test_partition_loaded",
                "degraded_replay_authorized", "corpus_extended"))):
        raise ValueError("complete successful clean training timing audit required")
    rows = report["episodes"]
    if [r["episode"] for r in rows] != episodes():
        raise ValueError("timing audit does not match exact shared design")
    if any(r.get("timing_pass") is not True or r.get("sensor_margin") is not True
           or set(r["horizons"]) != {"0.5", "1.0", "2.0", "3.0", "5.0"}
           or any(c.get("timing_pass") is not True for c in r["horizons"].values())
           for r in rows):
        raise ValueError("all forty timing checks must pass")
    selections = []
    for row in rows:
        # Resolve against the immutable six-sequence shared design, not a new schedule.
        shared = resolve("MH_02_easy", row["episode"]["id"])
        selections.append({"sequence": "MH_01_easy", "split": "train",
                           "episode": shared["episode"], "condition": shared["condition"],
                           "seed": shared["episode"]["seed"], "plan_sha256": shared["plan_sha256"]})
    return {"schema_version": "SHIELD_VIO_MH01_EXTENSION_PLAN_V1",
            "expected_added_runs": 9, "expected_total_runs": 63,
            "expected_partition_runs": {"train": 27, "calibration": 18, "validation": 18},
            "degraded_runs": selections, "clean_run_count": 1,
            "timing_integrity_pass": True, "replay_authorized": False,
            "training_authorized": False, "confirmatory": False, "test_partition_loaded": False,
            "corpus_extended": False,
            "claim_boundary": "Timing-only plan. Workflow provenance and explicit replay approval remain required."}


def verify(path, expected_sha256):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        verified_extract(path, expected_sha256, root)
        report = json.loads((root / "mh01_timing.json").read_text())
        result = extension_plan(report, assess(root))
    return {**result, "timing_artifact_zip_sha256": expected_sha256}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--zip", type=Path, required=True)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--run-json", type=Path, required=True)
    parser.add_argument("--artifacts-json", type=Path, required=True)
    parser.add_argument("--artifact-id", type=int, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    provenance = verify_provenance(
        json.loads(args.run_json.read_text()), json.loads(args.artifacts_json.read_text()),
        args.artifact_id, args.sha256,
    )
    result = verify(args.zip, args.sha256)
    args.output.write_text(json.dumps({**result, "workflow_provenance": provenance}, indent=2) + "\n")


if __name__ == "__main__":
    main()
