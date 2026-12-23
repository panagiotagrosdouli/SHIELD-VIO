"""Descriptive event diversity, censoring and intervention-confounding audit.

Never fits a model. Window counts are not independent replicates.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

ROLES = ("train", "calibration", "validation")
HORIZONS = ("0.5", "1.0", "2.0", "3.0", "5.0")


def fraction(a, b):
    return a / b if b else None


def group(rows):
    events = sum(r["failure_events"] for r in rows)
    return {
        "runs": len(rows),
        "sequences": sorted({r["key"][1] for r in rows}),
        "failure_events": events,
        "zero_event_runs": sum(r["failure_events"] == 0 for r in rows),
        "event_positive_runs": sum(r["failure_events"] > 0 for r in rows),
        "event_positive_sequences": sorted({r["key"][1] for r in rows if r["failure_events"]}),
    }


def counts(rows, horizon):
    totals = {k: sum(r["counts"][horizon][k] for r in rows)
              for k in ("positive", "negative", "excluded")}
    eligible = totals["positive"] + totals["negative"]
    return {**totals, "eligible": eligible,
            "positive_fraction": fraction(totals["positive"], eligible),
            "excluded_fraction": fraction(totals["excluded"], eligible + totals["excluded"])}


def review(report: dict) -> dict:
    if report.get("confirmatory") is not False:
        raise ValueError("development audit only")
    rows = report["runs"]
    if not rows:
        raise ValueError("at least one run required")
    identities, sequence_roles = set(), {}
    for row in rows:
        key = tuple(row["key"])
        role = row["split"]
        if (len(key) != 5 or key[0] != "euroc" or key[2] != "openvins"
                or key in identities or role not in ROLES
                or type(row["failure_events"]) is not int or row["failure_events"] < 0
                or set(row["counts"]) != set(HORIZONS)):
            raise ValueError("unexpected, duplicate or invalid development run")
        if sequence_roles.setdefault(key[1], role) != role:
            raise ValueError("sequence crosses development partitions")
        for values in row["counts"].values():
            if any(type(values[k]) is not int or values[k] < 0
                   for k in ("positive", "negative", "excluded")):
                raise ValueError("invalid window counts")
        identities.add(key)
    partitions = {}
    for role in ROLES:
        selected = [r for r in rows if r["split"] == role]
        clean = [r for r in selected if r["key"][3] == "clean"]
        degraded = [r for r in selected if r["key"][3] != "clean"]
        by_sequence = {s: group([r for r in selected if r["key"][1] == s])
                       for s in sorted({r["key"][1] for r in selected})}
        by_condition = {}
        for r in selected:
            key = (r["key"][3], r["key"][4])
            by_condition.setdefault(key, []).append(r)
        conditions = [{"condition": c, "seed": seed, **group(rs),
                       "by_horizon": {h: counts(rs, h) for h in HORIZONS}}
                      for (c, seed), rs in sorted(by_condition.items())]
        summary = group(selected)
        concentration = fraction(max((v["failure_events"] for v in by_sequence.values()), default=0),
                                 summary["failure_events"])
        horizons = {}
        for h in HORIZONS:
            all_counts, a, b = counts(selected, h), counts(clean, h), counts(degraded, h)
            # Fixed privileged two-score oracle: degraded=1, clean=0.
            # Group ties at score thresholds (non-interpolated average precision).
            p = all_counts["positive"]
            ap = None
            if p and a["eligible"] and b["eligible"]:
                ap = (b["positive"] / p * b["positive"] / b["eligible"]
                      + a["positive"] / p * p / all_counts["eligible"])
            horizons[h] = {**all_counts, "clean": a, "degraded": b,
                           "all_positives_in_degraded": bool(p and a["positive"] == 0),
                           "privileged_condition_oracle_ap": ap}
        partitions[role] = {**summary, "by_sequence": by_sequence, "by_condition": conditions,
                            "largest_sequence_event_share": concentration,
                            "clean_events": group(clean)["failure_events"],
                            "clean_zero_event_runs": group(clean)["zero_event_runs"],
                            "degraded_zero_event_runs": group(degraded)["zero_event_runs"],
                            "degraded_event_positive_runs": group(degraded)["event_positive_runs"],
                            "degraded_zero_event_sequences": sorted({r["key"][1] for r in degraded if r["failure_events"] == 0}),
                            "degraded_event_positive_sequences": group(degraded)["event_positive_sequences"],
                            "degraded_conditions_with_and_without_events": sorted({r["key"][3] for r in degraded if r["failure_events"] > 0} & {r["key"][3] for r in degraded if r["failure_events"] == 0}),
                            "degraded_events": group(degraded)["failure_events"],
                            "by_horizon": horizons}
    return {"schema_version": "SHIELD_VIO_EVENT_DIVERSITY_REVIEW_V1",
            "partitions": partitions, "source_sequences": sorted(sequence_roles),
            "distinct_runs": len(rows), "failure_events": sum(r["failure_events"] for r in rows),
            "confirmatory": False, "training_authorized": False, "test_partition_loaded": False,
            "claim_boundary": "Descriptive counts only. Condition oracle uses privileged intervention identity, not deployable features or model performance. Repeated conditions on the same sequence are dependent. No statistical sufficiency, independent-event or training claim."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    source = json.loads(args.input.read_text())
    result = review(source["targets"])
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({k: {h: {x: v[x] for x in ("positive", "negative", "excluded",
                  "privileged_condition_oracle_ap")} for h, v in p["by_horizon"].items()}
                     for k, p in result["partitions"].items()}, indent=2))


if __name__ == "__main__":
    main()
