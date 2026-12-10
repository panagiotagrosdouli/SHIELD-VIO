"""Check proposed episode timing against existing clean development artifacts only."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import yaml

from scripts.plan_stereo_diversity import plan
from shield_vio.datasets.splits import load_paper_split
from shield_vio.experiments.split_safe_development import load_canonical_prediction_run

HORIZONS = (0.5, 1.0, 2.0, 3.0, 5.0)


def timing_counts(timestamps, eligible, origin_ns, start_s, duration_s, horizon, tail_s):
    t = np.asarray(timestamps, dtype=np.int64)
    e = np.asarray(eligible, dtype=bool)
    if t.ndim != 1 or e.shape != t.shape or not len(t) or np.any(np.diff(t) <= 0):
        raise ValueError("invalid clean timestamp axis")
    onset = origin_ns + round(start_s * 1e9)
    end = origin_ns + round((start_s + duration_s) * 1e9)
    h = round(horizon * 1e9)
    pre = int(np.count_nonzero(e & (t + h < onset)))
    post = int(np.count_nonzero(e & (t >= end)))
    return {"pre_episode_eligible": pre, "post_episode_eligible": post,
            "state_tail_covers_margin": bool(t[-1] >= end + round(tail_s * 1e9)),
            "episode_after_first_state": bool(onset > t[0]),
            "timing_pass": bool(pre > 0 and post > 0 and onset > t[0]
                                and t[-1] >= end + round(tail_s * 1e9))}


def assess(root: Path, config: Path) -> dict:
    design = plan(config)
    cfg = yaml.safe_load(config.read_text())
    split = load_paper_split(Path(cfg["split_config"]))
    expected_hash = hashlib.sha256(Path(cfg["failure_config"]).read_bytes()).hexdigest()
    results = []
    clean = {}
    for item in design["runs"]:
        seq, role, episode = item["sequence"], item["split"], item["episode"]
        if seq not in clean:
            base = root / f"openvins-stereo-{seq}"
            path = base / "clean" / "canonical_v3"
            manifest = json.loads((path / "manifest.json").read_text())
            receipt = json.loads((base / "clean_bag_receipt.json").read_text())
            if (manifest["failure_config_sha256"] != expected_hash
                    or manifest["degradation_condition"] != "clean" or manifest["seed"] != 0
                    or receipt.get("confirmatory") is not False):
                raise ValueError("unexpected clean reference")
            origin = int(receipt["first_imu_ns"])
            last = int(receipt["last_imu_ns"])
            runs = {h: load_canonical_prediction_run(
                path, paper_split=split, requested_split=role, horizon_seconds=h,
                expected_dataset="euroc", expected_sequence=seq, expected_estimator="openvins")
                for h in HORIZONS}
            clean[seq] = (origin, last, runs)
        origin, last, runs = clean[seq]
        tail = cfg["minimum_post_episode_seconds"]
        counts = {str(h): timing_counts(run.timestamps_ns, run.eligible_mask, origin,
                  episode["start_s"], episode["duration_s"], h, tail)
                  for h, run in runs.items()}
        sensor_margin = last >= origin + round((episode["end_s"] + tail) * 1e9)
        result = {"sequence": seq, "split": role, "episode": episode,
                  "first_clean_state_s": (int(runs[2.0].timestamps_ns[0])-origin)*1e-9,
                  "last_clean_state_s": (int(runs[2.0].timestamps_ns[-1])-origin)*1e-9,
                  "sensor_tail_covers_margin": sensor_margin, "horizons": counts,
                  "timing_pass": sensor_margin and all(c["timing_pass"] for c in counts.values())}
        results.append(result)
    blocked = [{"sequence": r["sequence"], "episode_id": r["episode"]["id"],
                "first_clean_state_s": r["first_clean_state_s"],
                "last_clean_state_s": r["last_clean_state_s"],
                "failed_horizons": [h for h,c in r["horizons"].items() if not c["timing_pass"]]}
               for r in results if not r["timing_pass"]]
    return {"planned_runs": len(results), "timing_passed": len(results)-len(blocked),
            "timing_blocked": len(blocked), "blocked": blocked, "runs": results,
            "confirmatory": False, "training_authorized": False, "replay_authorized": False,
            "test_partition_loaded": False,
            "claim_boundary": "Timing feasibility using clean references only. Perturbed initialization, censoring and actual replay outcomes remain unknown. No schedule automatically changed."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--config", type=Path, default=Path("configs/paper/stereo_diversity_plan.yaml"))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = assess(args.root, args.config)
    args.output.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({k:v for k,v in report.items() if k != "runs"}, indent=2))


if __name__ == "__main__":
    main()
