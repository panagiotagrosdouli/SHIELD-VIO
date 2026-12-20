"""Experimental planar epoch transfer and fail-closed Nav2 recovery contract.

Pure logic only. No ROS publishers, actuator authority, or simulator truth.
"""
from dataclasses import dataclass
from enum import Enum, auto
import math


def wrap(a):
    return math.atan2(math.sin(a),math.cos(a))


def compose(a,b):
    x,y,yaw=a; u,v,angle=b; c,s=math.cos(yaw),math.sin(yaw)
    return x+c*u-s*v,y+s*u+c*v,wrap(yaw+angle)


def inverse(a):
    x,y,yaw=a; c,s=math.cos(yaw),math.sin(yaw)
    return -c*x-s*y,s*x-c*y,wrap(-yaw)


def distance(a,b):
    d=compose(inverse(a),b)
    return math.hypot(*d[:2]),abs(wrap(d[2]))


@dataclass(frozen=True)
class EpochTransfer:
    """Fixed SE(2) transforms; valid for a held, nonmoving restart only."""
    previous_stamp: int
    anchor_stamp: int
    odom_from_fresh: tuple
    map_from_odom: tuple

    @classmethod
    def from_estimates(cls, previous_stamp, previous_odom, anchor_stamp, fresh_pose, map_from_fresh):
        if not isinstance(previous_stamp,int) or not isinstance(anchor_stamp,int) or previous_stamp<0 or anchor_stamp<=previous_stamp:
            raise ValueError('epoch timestamps must be strictly ordered')
        if any(len(p)!=3 or not all(math.isfinite(x) for x in p) for p in (previous_odom,fresh_pose,map_from_fresh)):
            raise ValueError('invalid planar estimates')
        odom_from_fresh=compose(previous_odom,inverse(fresh_pose))
        return cls(previous_stamp,anchor_stamp,odom_from_fresh,compose(map_from_fresh,inverse(odom_from_fresh)))

    def odom_pose(self,stamp,raw):
        if stamp<self.anchor_stamp or len(raw)!=3 or not all(math.isfinite(x) for x in raw):
            raise ValueError('invalid or pre-anchor sample')
        return compose(self.odom_from_fresh,raw)


class Phase(Enum):
    RUN=auto(); CANCEL_PENDING=auto(); STOP_CONFIRM=auto(); RESTART_PENDING=auto()
    LOCALIZE=auto(); TRANSFER_PENDING=auto(); REPLAN_PENDING=auto(); FAILED=auto()


class RecoveryContract:
    """One opaque attempt token; out-of-order acknowledgements cannot release motion.

    Adapter must attest each transition from actual ROS events, not timers alone.
    Wall-time deadlines are supplied by the caller's monotonic clock. No retries.
    """
    def __init__(self, timeout_s=120.):
        if not math.isfinite(timeout_s) or timeout_s<=0: raise ValueError('invalid timeout')
        self.phase=Phase.RUN; self.token=0; self.last_wall=None; self.deadline=None
        self.timeout_s=timeout_s; self.goal=None; self.reason=None

    @property
    def motion_allowed(self):
        return self.phase is Phase.RUN

    def fail(self,reason):
        self.phase=Phase.FAILED; self.reason=reason
        return False

    def tick(self,wall):
        if not math.isfinite(wall) or (self.last_wall is not None and wall<self.last_wall):
            return self.fail('invalid monotonic clock')
        self.last_wall=wall
        if self.deadline is not None and wall>=self.deadline and self.phase not in (Phase.RUN,Phase.FAILED):
            return self.fail('recovery deadline')
        return self.phase is not Phase.FAILED

    def begin(self,wall,goal):
        if not self.tick(wall) or self.phase is not Phase.RUN: return None
        if not isinstance(goal,str) or not goal: self.fail('missing goal identity'); return None
        self.token+=1; self.goal=goal; self.deadline=wall+self.timeout_s; self.phase=Phase.CANCEL_PENDING
        return self.token

    def advance(self,wall,token,phase,*,verified=False,goal=None):
        if not self.tick(wall) or token!=self.token or self.phase is not phase: return False
        if not verified: return self.fail('negative '+phase.name+' evidence')
        next_phase={Phase.CANCEL_PENDING:Phase.STOP_CONFIRM,Phase.STOP_CONFIRM:Phase.RESTART_PENDING,
                    Phase.RESTART_PENDING:Phase.LOCALIZE,Phase.LOCALIZE:Phase.TRANSFER_PENDING,
                    Phase.TRANSFER_PENDING:Phase.REPLAN_PENDING,Phase.REPLAN_PENDING:Phase.RUN}.get(phase)
        if next_phase is None: return False
        if phase is Phase.REPLAN_PENDING and goal!=self.goal: return self.fail('replanned goal identity mismatch')
        self.phase=next_phase
        if next_phase is Phase.RUN: self.deadline=None
        return True
