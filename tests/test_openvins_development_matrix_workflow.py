from pathlib import Path
import subprocess

import yaml


ROOT = Path(__file__).resolve().parents[1]


def test_openvins_matrix_is_development_only_and_requires_pilot():
    matrix = yaml.safe_load(
        (ROOT / ".github/workflows/openvins-development-matrix.yml").read_text()
    )
    registry = yaml.safe_load(
        (ROOT / "configs/paper/euroc_development_sources.yaml").read_text()
    )
    splits = yaml.safe_load(
        (ROOT / "configs/paper/public_dataset_splits.yaml").read_text()
    )
    jobs = matrix["jobs"]
    sequences = jobs["replay"]["strategy"]["matrix"]["sequence"]
    allowed = {r["sequence"] for k in ("train", "calibration", "validation") for r in splits[k]}
    held_out = {r["sequence"] for k in ("test", "shifted_test") for r in splits[k]}
    assert len(sequences) == len(set(sequences)) == 6
    assert set(sequences) == set(registry["sequences"])
    assert set(sequences) <= allowed
    assert not (set(sequences) & held_out)
    assert jobs["replay"]["needs"] == "pilot-gate"
    assert jobs["replay"]["strategy"]["max-parallel"] == 2
    gate = jobs["pilot-gate"]["steps"][0]["run"]
    assert '.conclusion == "success"' in gate
    assert 'openvins-stereo-mh02' in gate
    assert 'training_authorized": False' in jobs["audit"]["steps"][-2]["run"]
    trigger = matrix.get("on", matrix.get(True))
    assert set(trigger) == {"workflow_dispatch"}


def test_reusable_stereo_workflow_checks_registered_split():
    workflow = yaml.safe_load(
        (ROOT / ".github/workflows/openvins-stereo-development.yml").read_text()
    )
    trigger = workflow.get("on", workflow.get(True))
    assert trigger["workflow_call"]["inputs"]["sequence"]["required"] is True
    steps = workflow["jobs"]["replay"]["steps"]
    metadata = next(s for s in steps if s.get("id") == "metadata")
    assert "held-out sequence forbidden" in metadata["run"]
    labels = next(s for s in steps if s.get("name") == "Import and build separate V3 labels")
    assert "steps.metadata.outputs.split" in labels["run"]


def test_matrix_discovers_canonical_artifacts(tmp_path):
    matrix = yaml.safe_load(
        (ROOT / ".github/workflows/openvins-development-matrix.yml").read_text()
    )
    step = next(s for s in matrix["jobs"]["audit"]["steps"]
                if s.get("name") == "Audit matched reconstructed-bag runs separately")
    discovery = next(line for line in step["run"].splitlines()
                     if line.startswith("mapfile -t roots "))
    expected = []
    for condition in ("clean", "noise"):
        root = tmp_path / "collected" / "openvins-stereo-MH_02_easy" / condition
        for directory in ("canonical_v3", "imported"):
            path = root / directory / "manifest.json"
            path.parent.mkdir(parents=True)
            path.write_text("{}")
            if directory == "canonical_v3":
                expected.append(str(path.parent.relative_to(tmp_path)))
    result = subprocess.run(
        ["bash", "-ec", discovery + '\n' + 'printf "%s\\n" "${roots[@]}"'],
        cwd=tmp_path, check=True, capture_output=True, text=True,
    )
    assert result.stdout.splitlines() == sorted(expected)


def test_matrix_runs_integrity_preflight_before_count_audit():
    matrix = yaml.safe_load(
        (ROOT / ".github/workflows/openvins-development-matrix.yml").read_text()
    )
    steps = matrix["jobs"]["audit"]["steps"]
    assert any("scripts.check_stereo_matrix_preflight" in s.get("run", "") for s in steps)
