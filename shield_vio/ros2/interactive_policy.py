"""Manual fault controls are strictly isolated from scheduled comparison arms."""
from dataclasses import dataclass


@dataclass
class ManualFault:
    kind: str = "none"
    start_ns: int = -1
    end_ns: int = -1

    def request(self, name, now_ns):
        if name == "none":
            self.kind, self.start_ns, self.end_ns = "none", -1, -1
        elif name in ("camera_blackout", "gyro_bias"):
            duration = 5 if name == "camera_blackout" else 10
            self.kind, self.start_ns = name, now_ns
            self.end_ns = now_ns + duration * 10**9
        else:
            return False
        return True

    def active(self, stamp_ns):
        return self.kind if self.start_ns <= stamp_ns < self.end_ns else "none"
