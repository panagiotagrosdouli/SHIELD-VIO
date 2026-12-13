from copy import deepcopy
from zipfile import ZipFile

import pytest

from scripts.audit_mh01_clean_timing import episodes
from scripts.gate_mh01_extension import (
    CLEAN_ATTEMPT, CLEAN_BRANCH, CLEAN_HEAD, CLEAN_RUN_ID, CLEAN_WORKFLOW,
    REPOSITORY, REQUIRED, digest, extension_plan, verified_extract, verify_provenance,
)


def report():
    return {"sequence": "MH_01_easy", "split": "train",
            "timing_passed": 8, "timing_blocked": 0, "confirmatory": False,
            "training_authorized": False, "test_partition_loaded": False,
            "degraded_replay_authorized": False, "corpus_extended": False,
            "episodes": [{"episode": e, "timing_pass": True, "sensor_margin": True,
                          "horizons": {h: {"timing_pass": True}
                                       for h in ("0.5", "1.0", "2.0", "3.0", "5.0")}}
                         for e in episodes()]}


def test_exact_extension_plan():
    r = report()
    result = extension_plan(r, deepcopy(r))
    assert len(result["degraded_runs"]) == 8
    assert len({(e["condition"], e["seed"]) for e in result["degraded_runs"]}) == 8
    assert result["expected_total_runs"] == 63
    assert not result["replay_authorized"]
    assert not result["training_authorized"]


def test_reject_changed_report():
    r = report()
    changed = deepcopy(r)
    changed["timing_blocked"] = 1
    with pytest.raises(ValueError, match="differs"):
        extension_plan(changed, r)


@pytest.mark.parametrize("change", ["blocked", "heldout", "missing_horizon", "wrong_episode", "failed_horizon"])
def test_fail_closed(change):
    r = report()
    if change == "blocked":
        r["timing_blocked"] = 1
    elif change == "heldout":
        r["test_partition_loaded"] = True
    elif change == "missing_horizon":
        del r["episodes"][0]["horizons"]["0.5"]
    elif change == "wrong_episode":
        r["episodes"][0]["episode"]["start_s"] = 61.0
    else:
        r["episodes"][0]["horizons"]["0.5"]["timing_pass"] = False
    with pytest.raises(ValueError):
        extension_plan(r, deepcopy(r))


def test_zip_only_extracts_expected_members(tmp_path):
    path = tmp_path / "input.zip"
    with ZipFile(path, "w") as archive:
        for name in REQUIRED:
            archive.writestr(name, "fixture")
        archive.writestr("../escape.txt", "ignored")
    root = tmp_path / "output"
    with pytest.raises(ValueError, match="digest mismatch"):
        verified_extract(path, "0" * 64, root)
    verified_extract(path, digest(path), root)
    assert all((root / name).is_file() for name in REQUIRED)
    assert not (tmp_path / "escape.txt").exists()


def provenance():
    repo = {"id": 1291011352, "full_name": REPOSITORY}
    run = {"id": CLEAN_RUN_ID, "head_sha": CLEAN_HEAD, "head_branch": CLEAN_BRANCH,
           "path": CLEAN_WORKFLOW, "event": "pull_request", "run_attempt": CLEAN_ATTEMPT,
           "repository": repo.copy(), "head_repository": repo.copy(),
           "status": "completed", "conclusion": "success"}
    artifact = {"id": 123, "name": "mh01-clean-timing", "expired": False,
                "digest": "sha256:" + "a" * 64,
                "workflow_run": {"id": CLEAN_RUN_ID, "head_sha": CLEAN_HEAD,
                                 "head_branch": CLEAN_BRANCH, "repository_id": repo["id"],
                                 "head_repository_id": repo["id"]}}
    return run, {"artifacts": [artifact]}


def test_pinned_workflow_provenance():
    run, listing = provenance()
    assert verify_provenance(run, listing, 123, "a" * 64)["run_id"] == CLEAN_RUN_ID


@pytest.mark.parametrize("change", ["running", "failed", "head", "attempt", "repo",
                                    "digest", "expired", "linked_run", "duplicate", "id"])
def test_reject_wrong_workflow_provenance(change):
    run, listing = provenance()
    artifact = listing["artifacts"][0]
    if change == "running":
        run["status"] = "in_progress"
    elif change == "failed":
        run["conclusion"] = "failure"
    elif change == "head":
        run["head_sha"] = "b" * 40
    elif change == "attempt":
        run["run_attempt"] += 1
    elif change == "repo":
        run["head_repository"]["full_name"] = "untrusted/fork"
    elif change == "digest":
        artifact["digest"] = "sha256:" + "b" * 64
    elif change == "expired":
        artifact["expired"] = True
    elif change == "linked_run":
        artifact["workflow_run"]["id"] += 1
    elif change == "duplicate":
        listing["artifacts"].append(deepcopy(artifact))
    else:
        artifact["id"] = 456
    with pytest.raises(ValueError):
        verify_provenance(run, listing, 123, "a" * 64)
