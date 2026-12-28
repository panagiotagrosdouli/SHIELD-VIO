"""Opt-in exploratory simulation profiles; legacy mission defaults remain unchanged."""

from __future__ import annotations

import math

from shield_vio.ros2.mission_policy import fault_at, obstacle_target

SCENES = ("lab", "indoor", "warehouse")
FAULT_PROFILES = ("combined", "camera", "imu")
OBSTACLE_MODES = ("moving", "parked")

# Relative to the initial *estimated* map pose, never to Gazebo truth.
LAB_GOALS = (
    (1.4, 0.0, 0.0),
    (1.4, 1.2, math.pi / 2),
    (0.0, 1.2, math.pi),
    (0.0, 0.0, -math.pi / 2),
) * 2

INDOOR_GOALS = (
    (1.0, 0.0, 0.0),
    (4.8, 0.0, 0.0),
    (4.8, 3.3, math.pi / 2),
    (1.0, 3.3, math.pi),
    (1.0, 0.0, -math.pi / 2),
    (0.0, 0.0, math.pi),
)

# The racks occupy the far side of the warehouse. These waypoints stay in the
# free aisle, then approach the rack face without using simulator coordinates
# as a runtime pose source.
WAREHOUSE_GOALS = (
    (1.0, 0.8, 0.0),
    (6.6, 0.8, 0.0),
    (6.6, 2.6, math.pi / 2),
    (0.8, 2.6, math.pi),
    (0.8, 0.8, -math.pi / 2),
) * 2


def goal_route(scene: str, smoke: bool = False):
    if scene not in SCENES:
        raise ValueError(f"unknown scene: {scene}")
    if smoke:
        return ((1.0, 0.0, 0.0),)
    return {
        "lab": LAB_GOALS,
        "indoor": INDOOR_GOALS,
        "warehouse": WAREHOUSE_GOALS,
    }[scene]


def scheduled_fault(elapsed: float, profile: str) -> str:
    """Subset the existing registered intervals, never expose them to the supervisor."""
    if profile not in FAULT_PROFILES:
        raise ValueError(f"unknown fault profile: {profile}")
    fault = fault_at(elapsed)
    if profile == "combined":
        return fault
    return fault if fault == {"camera": "camera_blackout", "imu": "gyro_bias"}[profile] else "none"


def obstacle_position_target(elapsed: float, mode: str, scene: str = "lab") -> float:
    if mode not in OBSTACLE_MODES:
        raise ValueError(f"unknown obstacle mode: {mode}")
    if scene not in SCENES:
        raise ValueError(f"unknown scene: {scene}")
    if mode == "parked":
        return 0.0
    target = obstacle_target(elapsed)
    return min(target, 0.5) if scene == "indoor" else target


def validate_options(scene, condition, profile, obstacle, smoke=False, interactive=False):
    if scene not in SCENES or condition not in ("clean", "fault", "manual"):
        raise ValueError("invalid scene or condition")
    if profile not in FAULT_PROFILES or obstacle not in OBSTACLE_MODES:
        raise ValueError("invalid fault or obstacle profile")
    if scene in ("lab", "warehouse") and (profile != "combined" or obstacle != "moving"):
        raise ValueError("alternate fault/obstacle profiles require scene:=indoor")
    if condition != "fault" and profile != "combined":
        raise ValueError("fault profile subsets require condition:=fault")
    if condition == "manual" and not interactive:
        raise ValueError("manual requires interactive operation")
    if smoke and (scene not in ("indoor", "warehouse") or condition != "clean" or interactive):
        raise ValueError("smoke requires headless clean indoor or warehouse operation")
