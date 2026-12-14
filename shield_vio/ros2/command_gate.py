"""Research-only bounded command gate; pure Python, independent of ROS transport."""
from __future__ import annotations

import math

from shield_vio.navigation.closed_loop import NavigationShield, ShieldInputs


class CommandGate:
    def __init__(self):
        self.shield = NavigationShield(dwell_steps=5)
        self.armed = False
        self.command = None
        self.health = None
        self.last_clock = None

    def disarm(self):
        self.armed = False

    def set_command(self, v, w, received):
        if not all(math.isfinite(x) for x in (v, w, received)):
            self.command = None
            self.disarm()
            return
        self.command = (v, w, received)

    def set_health(self, risk, covariance, visual, imu, received):
        if (not all(math.isfinite(x) for x in (risk, covariance, visual, imu, received))
                or not all(0 <= x <= 1 for x in (risk, visual, imu)) or covariance < 0):
            self.health = None
            self.disarm()
            return
        self.health = (ShieldInputs(risk, covariance, visual, imu, recovery_feasible=False), received)

    def fresh(self, now):
        return (self.command is not None and self.health is not None
                and 0 <= now - self.command[-1] <= 0.25
                and 0 <= now - self.health[-1] <= 0.25)

    def arm(self, now):
        if not self.fresh(now):
            return False
        x = self.health[0]
        if (x.failure_probability >= 0.20 or x.visual_quality < 0.35
                or x.imu_health < 0.15 or x.covariance_trace > 4):
            return False
        # Explicit arm only with a fresh zero upstream command.
        if self.command[:2] != (0.0, 0.0):
            return False
        self.shield = NavigationShield(dwell_steps=5)
        self.armed = True
        return True

    def step(self, now):
        if not math.isfinite(now) or (self.last_clock is not None and now < self.last_clock):
            self.disarm()
            self.command = self.health = None
        self.last_clock = now
        if not self.fresh(now):
            self.disarm()
            return 0.0, 0.0, "STALE_OR_MISSING"
        if not self.armed:
            return 0.0, 0.0, "DISARMED"
        result = self.shield.update(self.health[0])
        if result.speed_scale == 0:
            self.disarm()
        v, w = self.command[:2]
        return (max(-0.15, min(0.15, v)) * result.speed_scale,
                max(-0.5, min(0.5, w)) * result.speed_scale, result.state.value)
