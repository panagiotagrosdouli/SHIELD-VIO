from pathlib import Path

import yaml


def test_postrun_audit_restricts_source_and_never_grants_training():
    path = Path(__file__).resolve().parents[1] / ".github/workflows/stereo-matrix-postrun.yml"
    workflow = yaml.safe_load(path.read_text())
    trigger = workflow.get("on", workflow.get(True))
    assert trigger["workflow_run"]["types"] == ["completed"]
    assert trigger["workflow_run"]["branches"] == ["main"]
    assert workflow["permissions"] == {"contents": "read", "actions": "read"}
    steps = workflow["jobs"]["audit"]["steps"]
    checkout = steps[0]["with"]
    assert checkout["ref"] == "${{ github.sha }}"
    assert checkout["persist-credentials"] is False
    source = next(s["run"] for s in steps if s.get("id") == "source")
    for fragment in ('head_repository.full_name', 'head_branch == "main"',
                     'status == "completed"', 'event == "workflow_dispatch"',
                     'openvins-development-matrix.yml'):
        assert fragment in source
    audit = next(s["run"] for s in steps if s.get("name") == "Audit data only using current trusted code")
    assert "scripts.check_stereo_matrix_preflight" in audit
    assert '"training_authorized": False' in audit
    assert '"test_partition_loaded": False' in audit
