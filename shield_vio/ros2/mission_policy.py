"""Causal simulator-only supervisory policy, not a calibrated failure predictor."""
from dataclasses import dataclass
import math


def fault_at(elapsed):
    if 25 <= elapsed < 30:
        return "camera_blackout"
    if 55 <= elapsed < 65:
        return "gyro_bias"
    return "none"


def obstacle_target(elapsed):
    return -2.0 if int(max(0, elapsed) // 12) % 2 == 0 else 1.0


@dataclass
class Supervisor:
    shield: bool
    healthy_since: float | None = None

    def step(self, now, command, scan_ok, sensor_ok, map_ok, score):
        # Independent collision/watchdog guard is identical in both arms.
        if (not scan_ok or command is None or not math.isfinite(now)
                or not all(math.isfinite(x) for x in command)):
            self.healthy_since = None
            return 0., 0., "INDEPENDENT_STOP"
        if self.shield:
            if not sensor_ok or not map_ok or not math.isfinite(score) or score >= .8:
                self.healthy_since = None
                return 0., 0., "HOLD_RELOCALIZE"
            if self.healthy_since is None:
                self.healthy_since = now
            if now - self.healthy_since < 2:
                return 0., 0., "RECOVERY_DWELL"
        scale = .4 if self.shield and score >= .4 else 1.
        return (max(-.15, min(.15, command[0])) * scale,
                max(-.5, min(.5, command[1])) * scale,
                "SLOW" if scale < 1 else "RUN")
