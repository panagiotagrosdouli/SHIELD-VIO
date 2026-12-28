"""Runtime-independent coordinator for a guarded in-mission recovery.

This module contains no ROS publishers, actuator authority, simulator truth,
or timers that can manufacture evidence. A ROS adapter must call the methods
only after observing the corresponding event on the real topics/services.
"""
from dataclasses import dataclass
import math

from shield_vio.ros2.recovery_contract import Phase, RecoveryContract


_STOP_STATES = frozenset(("INDEPENDENT_STOP", "HOLD_DIVERGENCE", "HOLD_RELOCALIZE",
                          "RECOVERY_DWELL", "OPERATOR_HOLD", "WAIT_COMMAND", "IDLE_READY"))
_MOTION_STATES = frozenset(("RUN", "SLOW"))


@dataclass(frozen=True)
class RecoveryBaseline:
    """Evidence watermarks captured before the estimator restart."""

    epoch: int
    odom_stamp_ns: int
    tf_stamp_ns: int


class MissionRecoveryCoordinator:
    """Sequence cancellation, restart, localization, and guarded replan.

    ``False`` means that the required evidence has not arrived yet; it does
    not advance the contract. Invalid evidence or an out-of-order event
    latches the contract in FAILED through :class:`RecoveryContract`.
    """

    def __init__(self, timeout_s=120., dwell_s=2.):
        if not math.isfinite(dwell_s) or dwell_s < 0:
            raise ValueError("invalid recovery dwell")
        self.contract = RecoveryContract(timeout_s)
        self.dwell_s = dwell_s
        self.baseline = None
        self.latest_epoch = None
        self.stable_since = None

    @property
    def phase(self):
        return self.contract.phase

    @property
    def motion_allowed(self):
        return self.contract.motion_allowed

    @property
    def reason(self):
        return self.contract.reason

    def begin(self, wall, goal, *, epoch, odom_stamp_ns, tf_stamp_ns):
        """Start one recovery attempt from a concrete pre-recovery snapshot."""
        if (type(epoch) is not int or epoch < 0 or type(odom_stamp_ns) is not int
                or odom_stamp_ns < 0 or type(tf_stamp_ns) is not int or tf_stamp_ns < 0):
            self.contract.fail("invalid recovery baseline")
            return None
        token = self.contract.begin(wall, goal)
        if token is not None:
            self.baseline = RecoveryBaseline(epoch, odom_stamp_ns, tf_stamp_ns)
            self.latest_epoch = epoch
            self.stable_since = None
        return token

    def confirm_cancel(self, wall, token, *, cancelled, supervisor_state):
        """Consume observed cancellation and stop-state evidence in order."""
        if not cancelled or supervisor_state not in _STOP_STATES:
            return False
        if self.phase is Phase.CANCEL_PENDING:
            return self.contract.advance(wall, token, Phase.CANCEL_PENDING, verified=True)
        if self.phase is Phase.STOP_CONFIRM:
            return self.contract.advance(wall, token, Phase.STOP_CONFIRM, verified=True)
        return self.phase is Phase.RESTART_PENDING

    def observe_restart_epoch(self, wall, token, *, epoch):
        """Accept only a strictly newer externally observed estimator epoch."""
        if type(epoch) is not int or self.baseline is None or epoch <= self.latest_epoch:
            return False
        if self.phase is not Phase.RESTART_PENDING:
            return False
        if not self.contract.advance(wall, token, Phase.RESTART_PENDING, verified=True):
            return False
        self.latest_epoch = epoch
        return True

    def observe_localization(self, wall, token, *, epoch, odom_stamp_ns, tf_stamp_ns,
                             map_tf_available):
        """Require fresh post-epoch odometry and map TF before transfer."""
        if (self.phase is not Phase.LOCALIZE or self.baseline is None
                or epoch != self.latest_epoch or not map_tf_available
                or type(odom_stamp_ns) is not int or type(tf_stamp_ns) is not int
                or odom_stamp_ns <= self.baseline.odom_stamp_ns
                or tf_stamp_ns <= self.baseline.tf_stamp_ns):
            return False
        return self.contract.advance(wall, token, Phase.LOCALIZE, verified=True)

    def ready_for_replan(self, wall, token, *, supervisor_state, health_ok=False):
        """Require healthy live signals while the robot remains stopped.

        After cancellation, ``WAIT_COMMAND`` or ``IDLE_READY`` is expected when Nav2 is
        no longer publishing a command. Requiring RUN/SLOW here would create a
        circular gate. Motion remains disallowed until the new goal is
        accepted; health telemetry, not command presence, gates the replan.
        """
        if self.phase is not Phase.TRANSFER_PENDING:
            return self.phase is Phase.REPLAN_PENDING
        if supervisor_state not in _MOTION_STATES | {"IDLE_READY", "WAIT_COMMAND"} or not health_ok:
            self.stable_since = None
            return False
        if self.stable_since is None:
            self.stable_since = wall
            return False
        if not math.isfinite(wall) or wall - self.stable_since < self.dwell_s:
            return False
        return self.contract.advance(wall, token, Phase.TRANSFER_PENDING, verified=True)

    def acknowledge_replan(self, wall, token, *, goal):
        """Release the contract only after the new Nav2 goal is accepted."""
        if self.phase is not Phase.REPLAN_PENDING:
            return False
        return self.contract.advance(wall, token, Phase.REPLAN_PENDING,
                                     verified=True, goal=goal)

