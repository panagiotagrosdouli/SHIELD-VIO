"""Causal simulator-only supervisory policy, not a calibrated failure predictor."""
from collections import deque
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


class OdomDivergenceGuard:
    """Experimental causal consistency latch; raw VIO remains published.

    A ground robot commanded at <=0.15 m/s cannot sustain a 0.6 m/s net
    estimated translation. The fourfold margin allows estimator corrections;
    it is a conservative engineering threshold, not calibrated risk.
    """

    def __init__(self):
        self.samples = deque()
        self.excess_since = None
        self.window_speed_mps = None
        self.latched = False

    def observe(self, stamp_ns, xyz):
        if self.latched:
            return True
        if not all(math.isfinite(x) for x in xyz):
            self.latched = True
            return True
        if self.samples:
            gap = stamp_ns - self.samples[-1][0]
            if gap <= 0:
                return False
            if gap > 500_000_000:
                self.samples.clear()
                self.excess_since = None
                self.window_speed_mps = None
        self.samples.append((stamp_ns, tuple(xyz)))
        while len(self.samples) > 1 and stamp_ns-self.samples[1][0] >= 1_000_000_000:
            self.samples.popleft()
        origin_ns, origin = self.samples[0]
        dt = (stamp_ns-origin_ns)/1e9
        if dt < 1:
            return False
        self.window_speed_mps = math.dist(xyz, origin)/dt
        if self.window_speed_mps > .6:
            if self.excess_since is None:
                self.excess_since = stamp_ns
            elif stamp_ns-self.excess_since >= 500_000_000:
                self.latched = True
        else:
            self.excess_since = None
        return self.latched


@dataclass
class Supervisor:
    shield: bool
    healthy_since: float | None = None

    def step(self, now, command, scan_ok, sensor_ok, map_ok, score, odom_consistent=True):
        # Independent collision/watchdog guard is identical in both arms.
        if (not scan_ok or not math.isfinite(now)
                or (command is not None and not all(math.isfinite(x) for x in command))):
            self.healthy_since = None
            return 0., 0., "INDEPENDENT_STOP"
        if command is None:
            self.healthy_since = None
            if self.shield and not odom_consistent:
                return 0., 0., "HOLD_DIVERGENCE"
            if self.shield and (not sensor_ok or not map_ok or not math.isfinite(score) or score >= .8):
                return 0., 0., "HOLD_RELOCALIZE"
            return 0., 0., "WAIT_COMMAND"
        if self.shield:
            if not odom_consistent:
                self.healthy_since = None
                return 0., 0., "HOLD_DIVERGENCE"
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
