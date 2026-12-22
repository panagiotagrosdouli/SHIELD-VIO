"""Offline preflight contract; never publishes TF or authorizes motion."""
import math


def _pose(value):
    return (isinstance(value, (list, tuple)) and len(value) == 3
            and all(type(x) in (int, float) and math.isfinite(x) for x in value))


def preflight(candidate, observation):
    """Check proposed transfer against runtime observations.

    Observations are receipts, not independently authenticated ROS evidence.
    A pass permits further stationary integration testing only.
    """
    out = {"passed": False, "motion_authorized": False,
           "tf_published": False, "diagnostic_only": True}
    checks = {
        "candidate_passed": candidate.get("passed") is True,
        "candidate_non_actuating": candidate.get("motion_authorized") is False,
        "candidate_truth_free": candidate.get("truth_used") is False,
        "candidate_diagnostic": candidate.get("diagnostic_only") is True,
        "valid_transform": _pose(candidate.get("candidate_map_from_odom")),
        "odom_preserved": (
            candidate.get("odom_transform_changed") is False
            and _pose(candidate.get("odom_from_fresh"))
            and _pose(observation.get("odom_from_fresh"))
            and tuple(candidate["odom_from_fresh"]) == tuple(observation["odom_from_fresh"])),
        "exclusive_tf_owner": (
            isinstance(observation.get("expected_owner"), str)
            and bool(observation["expected_owner"].strip())
            and observation.get("map_odom_publishers") == [observation["expected_owner"]]),
        "stop_held": observation.get("stop_held") is True,
        "old_goal_cancelled": observation.get("old_goal_cancelled") is True,
        "truth_free_observation": observation.get("truth_used") is False,
        "fresh_observation": (
            type(candidate.get("support_end_ns")) is int
            and type(observation.get("stamp_ns")) is int
            and 0 <= observation["stamp_ns"] - candidate["support_end_ns"] <= 500_000_000),
    }
    out["checks"] = checks
    out["passed"] = all(checks.values())
    return out
