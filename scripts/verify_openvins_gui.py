"""Offline gate for actual graphical OpenVINS navigation, not a stereo-only claim."""
import argparse
import json
import math
from pathlib import Path

from scripts.verify_gui_motion import evaluate, read_rows


def gate(mission, truth, commands, graph, adapter, odom, frontend, revision, expected, video):
    report = evaluate(mission, truth, commands, graph)
    start, end = mission.get("start_ns", 0), mission.get("end_ns", 0)
    stamps = sorted({int(r["timestamp_ns"]) for r in odom
                     if start <= int(r["timestamp_ns"]) <= end
                     and all(math.isfinite(float(r[k])) for k in ("x", "y", "z"))})
    coverage = (len(stamps) >= 10 and stamps[0]-start <= 500_000_000
                and end-stamps[-1] <= 500_000_000
                and all(b-a <= 500_000_000 for a, b in zip(stamps, stamps[1:])))
    truth_segment = [r for r in truth if start <= int(r["timestamp_ns"]) <= end]
    truth_stamps = sorted({int(r["timestamp_ns"]) for r in truth_segment})
    truth_valid = (len(truth_stamps) >= 2 and truth_stamps[0]-start <= 100_000_000
                   and end-truth_stamps[-1] <= 100_000_000
                   and all(b-a <= 100_000_000 for a, b in zip(truth_stamps, truth_stamps[1:]))
                   and all(math.isfinite(float(r[k])) for r in truth_segment for k in ("x", "y")))
    streams = video.get("streams", [])
    duration = float(video.get("format", {}).get("duration", 0))
    recorded = (len(streams) == 1 and streams[0].get("width") == 1920
                and streams[0].get("height") == 1080 and math.isfinite(duration) and duration >= 3)
    report["checks"].update(
        pinned_openvins=frontend == "openvins" and revision == expected,
        live_fused_adapter=(adapter.get("source") == "/ov_msckf/shield_fused_odom"
                            and adapter.get("truth_used") is False
                            and adapter.get("accepted", 0) >= 10
                            and adapter.get("last_accepted_stamp_ns", 0) >= end-500_000_000),
        estimated_odom_coverage=coverage, independent_truth_coverage=truth_valid, actual_video=recorded,
        single_smoke_goal=mission.get("smoke") is True and mission.get("goal_count") == 1,
    )
    report.update(passed=all(report["checks"].values()), frontend=frontend,
                  odom_samples=len(stamps), video_duration_s=duration,
                  note="One graphical OpenVINS navigation smoke; not fault recovery or VIO accuracy validation.")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    root = parser.parse_args().root
    session = root/"session"
    try:
        report = gate(json.loads((root/"navigation_smoke.json").read_text()),
                      read_rows(session/"evaluation_only/truth.csv"),
                      read_rows(session/"commands.csv"),
                      json.loads((session/"slam/summary.json").read_text()),
                      json.loads((session/"vio_adapter.json").read_text()),
                      read_rows(session/"slam/odom.csv"),
                      (session/"frontend.txt").read_text().strip(),
                      (session/"openvins_revision.txt").read_text().strip(),
                      "69488123ed9362dd44b6f28e7f4680abbff1442b",
                      json.loads((root/"video-probe.json").read_text()))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        report = {"passed": False, "error": str(exc)}
    (root/"openvins_navigation_evidence.json").write_text(json.dumps(report, indent=2)+"\n")
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["passed"] else 1)


if __name__ == "__main__":
    main()
