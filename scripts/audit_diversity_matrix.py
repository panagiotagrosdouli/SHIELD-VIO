"""Gate and audit a bounded development-only diversity replay matrix."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import yaml

from scripts.audit_development_targets import audit_runs
from scripts.audit_event_diversity import review
from scripts.audit_preinjection_pair import audit
from scripts.audit_stereo_source_receipts import REGISTRY, audit_one
from scripts.plan_stereo_diversity import plan
from scripts.resolve_stereo_episode import CONFIG, resolve, verify

HORIZONS = (0.5, 1.0, 2.0, 3.0, 5.0)
PILOT_SEQUENCE = "MH_02_easy"
PILOT_EPISODE = "bias_drift_medium"


def items() -> list[dict]:
    runs = plan(CONFIG)["runs"]
    if len(runs) != 42:
        raise ValueError("expected exactly 42 registered development episodes")
    return [{"sequence": r["sequence"], "episode_id": r["episode"]["id"]} for r in runs]


def inspect(root: Path, sequence: str, episode_id: str, *, pilot: bool = False) -> dict:
    selection = resolve(sequence, episode_id)
    recorded = json.loads((root / "episode_selection.json").read_text())
    # Historical pilot revision differs from this audit's own checkout.
    selection["git_revision"] = recorded["git_revision"]
    if verify(selection, root) != recorded:
        raise ValueError("episode selection or linked receipts mismatch")
    registry = yaml.safe_load(REGISTRY.read_text())
    identity = audit_one(root, sequence, registry["sequences"][sequence],
                         registry["openvins_revision"])
    if not pilot and identity["historical_cam1_checksum_status"] != "predeclared_verified":
        raise ValueError("matrix acquisition must verify cam1 against frozen registry")
    clean, degraded = (root / name / "canonical_v3" for name in ("clean", "noise"))
    for path, condition, seed in (
        (clean, "clean", 0), (degraded, selection["condition"], selection["episode"]["seed"]),
    ):
        m = json.loads((path / "manifest.json").read_text())
        if ((m["dataset"], m["sequence"], m["estimator"], m["split"],
             m["degradation_condition"], m["seed"]) !=
                ("euroc", sequence, "openvins", selection["split"], condition, seed)
                or m.get("confirmatory") is not False
                or m.get("test_partition_loaded") is not False
                or m.get("evidence_level") != "PUBLIC_DATASET_DEVELOPMENT"):
            raise ValueError("unexpected canonical replay identity")
    cfg = yaml.safe_load(CONFIG.read_text())
    diagnostics = []
    for h in HORIZONS:
        actual = audit(clean, degraded, root / "degradation_receipt.json",
                       Path(cfg["split_config"]), Path(cfg["failure_config"]), h)
        stored = json.loads((root / f"preinjection_{h:g}.json").read_text())
        if actual != stored:
            raise ValueError("stored and recomputed pre-intervention diagnostics differ")
        if (any(actual[k] != 0 for k in (
                "unmatched_clean_preinjection_samples", "unmatched_degraded_preinjection_samples",
                "rows_with_feature_difference", "eligibility_disagreements", "label_disagreements"))
                or actual["jointly_eligible_preinjection_targets"] <= 0):
            raise ValueError("pre-intervention consistency blocked")
        diagnostics.append(actual)
    return {"sequence": sequence, "episode_id": episode_id, "split": selection["split"],
            "source": identity, "preinjection": diagnostics,
            "paired_targets": audit_runs([clean, degraded]), "confirmatory": False,
            "training_authorized": False, "test_partition_loaded": False}


def aggregate(root: Path) -> dict:
    results, blocked, degraded_roots = [], [], []
    expected = {f"openvins-stereo-{r['sequence']}-{r['episode_id']}" for r in items()}
    unexpected = sorted(p.name for p in root.iterdir() if p.name not in expected)
    for row in items():
        sequence, episode_id = row["sequence"], row["episode_id"]
        base = root / f"openvins-stereo-{sequence}-{episode_id}"
        try:
            result = inspect(base, sequence, episode_id)
            results.append(result)
            degraded_roots.append(base / "noise" / "canonical_v3")
        except (ValueError, KeyError, TypeError, OSError) as exc:
            blocked.append({**row, "reason": str(exc)})
    targets = audit_runs(degraded_roots) if degraded_roots else None
    return {"expected_episodes": 42, "verified_episodes": len(results),
            "blocked": blocked, "unexpected_entries": unexpected,
            "matrix_integrity_pass": len(results) == 42 and not blocked and not unexpected,
            "runs": results, "degraded_targets_only": targets,
            "event_diversity_review": review(targets) if targets else None,
            "confirmatory": False, "training_authorized": False, "test_partition_loaded": False,
            "claim_boundary": "Development descriptive counts only. Paired clean replays are controls, not additional independent trials. Pilot repeated in matrix but not counted twice. No fitting or held-out evaluation."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("plan", "pilot", "aggregate"))
    parser.add_argument("--root", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.mode == "plan":
        report = {"include": items()}
    elif args.mode == "pilot":
        report = inspect(args.root, PILOT_SEQUENCE, PILOT_EPISODE, pilot=True)
    else:
        report = aggregate(args.root)
    args.output.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({k: v for k, v in report.items()
                      if k not in ("runs", "degraded_targets_only", "event_diversity_review", "preinjection", "paired_targets")}, indent=2))
    if args.mode == "aggregate" and not report["matrix_integrity_pass"]:
        raise SystemExit("diversity matrix integrity blocked")


if __name__ == "__main__":
    main()
