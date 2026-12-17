"""Opt-in recovery evidence gate for research; not a certified safety controller."""
from dataclasses import dataclass
from enum import Enum


class RecoveryStatus(str, Enum):
    HOLD = "HOLD"
    VERIFYING = "VERIFYING"
    VERIFIED = "VERIFIED"


@dataclass(frozen=True)
class RecoveryEvidence:
    epoch: int
    estimator_ns: int
    independent_ns: int
    action_completed: bool
    estimator_healthy: bool
    independent_consistent: bool
    command_guard_healthy: bool
    shift_supported: bool


class RecoveryVerifier:
    """Require fresh, advancing, jointly healthy evidence for a continuous dwell.

    The caller must establish independence, source identity and validity of
    evidence. This class does not estimate localization error or arm hardware.
    A verified result is revocable and never an authorization to move alone.
    """
    def __init__(self, *, dwell_ns=2_000_000_000, max_age_ns=250_000_000,
                 max_gap_ns=250_000_000):
        if any(type(x) is not int or x<=0 for x in (dwell_ns,max_age_ns,max_gap_ns)):
            raise ValueError("positive integer nanosecond limits required")
        self.dwell_ns=dwell_ns
        self.max_age_ns=max_age_ns
        self.max_gap_ns=max_gap_ns
        self.epoch=0
        self.started=None
        self.last_now=None
        self.last_pair=None
        self.first_pair_time=None

    def begin(self, now_ns):
        if type(now_ns) is not int or now_ns<0:
            raise ValueError("invalid recovery clock")
        self.epoch+=1
        self.started=now_ns
        self.last_now=now_ns
        self.last_pair=None
        self.first_pair_time=None
        return self.epoch

    def _hold(self):
        self.last_pair=None
        self.first_pair_time=None
        return RecoveryStatus.HOLD

    def observe(self, now_ns, evidence: RecoveryEvidence | None):
        if self.started is None or type(now_ns) is not int or now_ns<0:
            return self._hold()
        if now_ns<self.last_now:
            self.started=None
            return self._hold()
        self.last_now=now_ns
        if not isinstance(evidence,RecoveryEvidence) or evidence.epoch!=self.epoch:
            return self._hold()
        pair=(evidence.estimator_ns,evidence.independent_ns)
        if any(type(t) is not int or t<self.started or not 0<=now_ns-t<=self.max_age_ns for t in pair):
            return self._hold()
        flags=(evidence.action_completed,evidence.estimator_healthy,
               evidence.independent_consistent,evidence.command_guard_healthy,evidence.shift_supported)
        if not all(v is True for v in flags):
            return self._hold()
        # Dwell uses the slower evidence clock, not the number of callback calls.
        if self.last_pair is not None:
            deltas=tuple(t-u for t,u in zip(pair,self.last_pair))
            if any(d<=0 for d in deltas):
                return self._hold()
            if any(d>self.max_gap_ns for d in deltas):
                self.first_pair_time=None
        if self.first_pair_time is None:
            self.first_pair_time=min(pair)
        self.last_pair=pair
        if min(pair)-self.first_pair_time>=self.dwell_ns:
            return RecoveryStatus.VERIFIED
        return RecoveryStatus.VERIFYING
