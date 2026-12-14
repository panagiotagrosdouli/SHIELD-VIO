"""Matched closed-loop fixed-altitude drone mission, research simulation only."""
from __future__ import annotations

import numpy as np

from shield_vio.navigation.closed_loop import NavigationShield, ShieldInputs

DT = 0.05
DURATION = 40.0
GOAL = np.array([18.0, 0.0])
RADIUS = 0.22
WALL = 1.4
# x_min, x_max, y_min, y_max: racks project into the aisle.
RACKS = ((7.0, 10.5, 0.72, WALL), (12.0, 15.0, -WALL, -0.72))
SCENARIOS = ("clean", "visual_dropout", "biased_visual")
SEEDS = (7, 11, 19, 23, 31, 43)


def clearance(p):
    x, y = p
    values = [WALL - abs(y) - RADIUS]
    for x0, x1, y0, y1 in RACKS:
        dx = max(x0 - x, 0.0, x - x1)
        dy = max(y0 - y, 0.0, y - y1)
        values.append(float(np.hypot(dx, dy)) - RADIUS)
    return min(values)


def clip_norm(v, maximum):
    return v * min(1.0, maximum / max(float(np.linalg.norm(v)), 1e-12))


def simulate(scenario, seed, protected):
    if scenario not in SCENARIOS:
        raise ValueError("unregistered scenario")
    # Exogenous noise is generated before either policy runs; no RNG consumption
    # differences after termination, or with a different measurement availability.
    n = round(DURATION / DT)
    rng = np.random.default_rng(seed)
    noise = rng.normal(size=(n, 8))
    shield = NavigationShield(dwell_steps=10)
    p, v = np.zeros(2), np.zeros(2)
    est = np.zeros(4)
    cov = np.eye(4) * 0.02
    f = np.eye(4)
    f[:2, 2:] = DT * np.eye(2)
    b = np.vstack([0.5 * DT**2 * np.eye(2), DT * np.eye(2)])
    h = np.hstack([np.eye(2), np.zeros((2, 2))])
    q = np.diag([0.0002, 0.0002, 0.005, 0.005]) * DT
    r = np.eye(2) * 0.05**2
    last_visual = 0.0
    visual_quality = 0.95
    last_nis = 0.0
    risk = 0.0
    collision = completed = False
    rows = []
    min_clearance = clearance(p)
    for k in range(n):
        t = k * DT
        # Faults are time-indexed, not triggered by policy position or errors.
        fault = scenario != "clean" and 5.0 <= t < 12.0
        drop = fault and scenario == "visual_dropout"
        biased = fault and scenario == "biased_visual"
        if k % 2 == 0:
            visual_quality = float(np.clip((0.08 if drop else 0.30 if biased else 0.95)
                                           + 0.015 * noise[k, 0], 0, 1))
            if not drop:
                # Proxy camera-localization measurement. Not rendered images or OpenVINS.
                measurement = p + 0.05 * noise[k, 1:3]
                if biased:
                    measurement += np.array([0.0, 0.9 * min(1.0, (t - 5.0) / 2.0)])
                residual = measurement - h @ est
                s = h @ cov @ h.T + r
                last_nis = float(residual @ np.linalg.solve(s, residual))
                gain = np.linalg.solve(s, h @ cov).T
                # Fixed gate; no oracle or condition flag in observer/controller.
                if last_nis <= 9.21:
                    est += gain @ residual
                    a = np.eye(4) - gain @ h
                    cov = a @ cov @ a.T + gain @ r @ gain.T
                    last_visual = t
        age = t - last_visual
        # Observable heuristic, not a trained or calibrated failure probability.
        risk = float(np.clip(0.65 * (1 - visual_quality)
                             + 0.20 * min(age / 1.0, 1)
                             + 0.10 * min(np.trace(cov) / 0.5, 1)
                             + 0.05 * min(last_nis / 9.21, 1), 0, 1))
        decision = shield.update(ShieldInputs(risk, float(np.trace(cov)), visual_quality,
                                             0.95, sensors_stale=age > 0.8,
                                             recovery_feasible=False))
        scale = decision.speed_scale if protected else 1.0
        # The inner velocity loop assumes an independent, noisy velocity sensor;
        # it is a simulation abstraction, not a VIO-only hover guarantee.
        velocity_measurement = v + 0.015 * noise[k, 3:5]
        desired = clip_norm(1.5 * (GOAL - est[:2]), 1.2) * scale
        acceleration = clip_norm((desired - velocity_measurement) / 0.35, 2.0)
        # Exogenous lateral disturbance and unmodelled IMU bias, same time series.
        applied = acceleration + np.array([0.0, 0.04 * noise[k, 5]])
        imu = applied + 0.04 * noise[k, 6:8] + np.array([0.0, 0.12 if drop else 0.01])
        next_p = p + DT * v + 0.5 * DT**2 * applied
        next_v = v + DT * applied
        # Conservative sampled swept clearance: subtract a bound on travel
        # between adjacent samples (clearance is 1-Lipschitz).
        step_distance = float(np.linalg.norm(next_p - p))
        swept = min(clearance(p + fraction * (next_p - p))
                    for fraction in np.linspace(0, 1, 11)) - step_distance / 20
        min_clearance = min(min_clearance, swept)
        error = float(np.linalg.norm(est[:2] - p))
        rows.append({"t": round(t, 6), "x": float(p[0]), "y": float(p[1]),
                     "est_x": float(est[0]), "est_y": float(est[1]),
                     "error": error, "risk_proxy": risk, "quality": visual_quality,
                     "speed": float(np.linalg.norm(v)), "speed_scale": float(scale),
                     "state": decision.state.value if protected else "UNSHIELDED",
                     "fault": bool(fault), "clearance": float(clearance(p))})
        p, v = next_p, next_v
        est = f @ est + b @ imu
        cov = f @ cov @ f.T + q
        if swept <= 0:
            collision = True
            break
        if np.linalg.norm(GOAL - p) < 0.35 and np.linalg.norm(v) < 0.25:
            completed = True
            break
    # Record terminal physical state at its own timestamp, without inventing a
    # measurement or a new decision.
    terminal = {"t": round((k + 1) * DT, 6), "x": float(p[0]), "y": float(p[1]),
                "est_x": float(est[0]), "est_y": float(est[1]),
                "error": float(np.linalg.norm(est[:2] - p)), "risk_proxy": None,
                "quality": None, "speed": float(np.linalg.norm(v)), "speed_scale": None,
                "state": "COLLISION_BOUND" if collision else "COMPLETE" if completed else "TIMEOUT",
                "fault": None, "clearance": float(clearance(p))}
    rows.append(terminal)
    return {"scenario": scenario, "seed": seed, "protected": protected, "collision_bound": collision,
            "completed": completed, "duration_s": terminal["t"], "min_clearance_bound_m": min_clearance,
            "localization_rmse_m": float(np.sqrt(np.mean([row["error"]**2 for row in rows]))),
            "intervention_s": DT * sum(row["speed_scale"] < 1 for row in rows[:-1]),
            "rows": rows}


def run_suite():
    return [simulate(scenario, seed, protected) for scenario in SCENARIOS
            for seed in SEEDS for protected in (False, True)]
