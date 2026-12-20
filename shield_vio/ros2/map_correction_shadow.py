"""Experimental non-actuating map correction consensus for independent odometry.

The local VIO gauge is immutable. No pose truth or command authorization.
"""
from collections import deque
from dataclasses import dataclass
import math
from statistics import median
from shield_vio.ros2.recovery_contract import compose,inverse,distance


@dataclass(frozen=True)
class Observation:
    stamp_ns: int
    vio: tuple
    stereo: tuple
    mapped: tuple


class CorrectionShadow:
    """Propose a map/VIO transform only with local motion and map consensus."""
    def __init__(self):
        self.previous=None; self.window=deque(maxlen=3)

    def step(self,obs):
        out={'candidate':None,'motion_authorized':False}
        if obs.stamp_ns<=0 or any(len(p)!=3 or not all(math.isfinite(x) for x in p) for p in (obs.vio,obs.stereo,obs.mapped)):
            self.window.clear(); self.previous=None; return out|{'reason':'invalid pose'}
        if self.previous is not None and obs.stamp_ns<=self.previous.stamp_ns:
            self.window.clear(); self.previous=None; return out|{'reason':'nonmonotonic observation'}
        previous=self.previous; self.previous=obs
        if previous is None or obs.stamp_ns-previous.stamp_ns>1_500_000_000:
            self.window.clear(); return out|{'reason':'initialization or observation gap'}
        dv=compose(inverse(previous.vio),obs.vio); ds=compose(inverse(previous.stereo),obs.stereo)
        dp,da=distance(dv,ds)
        out.update(local_position_disagreement_m=dp,local_yaw_disagreement_deg=math.degrees(da))
        if dp>.08 or da>math.radians(5):
            self.window.clear(); return out|{'reason':'local VIO/stereo disagreement'}
        candidate=compose(obs.mapped,inverse(obs.vio)); self.window.append((obs.stamp_ns,candidate))
        if len(self.window)<3 or self.window[-1][0]-self.window[0][0]<1_000_000_000:
            return out|{'reason':'insufficient correction support'}
        candidates=[p for _,p in self.window]
        if any(dp>.12 or da>math.radians(5) for i,a in enumerate(candidates) for dp,da in (distance(a,b) for b in candidates[i+1:])):
            return out|{'reason':'inconsistent global map corrections'}
        proposed=(median(p[0] for p in candidates),median(p[1] for p in candidates),math.atan2(sum(math.sin(p[2]) for p in candidates),sum(math.cos(p[2]) for p in candidates)))
        # Do not publish, do not move, do not rewrite historical VIO.
        return out|{'candidate':proposed,'reason':'consistent shadow candidate','support':len(candidates)}
