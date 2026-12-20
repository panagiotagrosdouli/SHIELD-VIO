"""Experimental, pure fail-closed command selection for one recovered simulator goal.

Not connected to ROS or motors. The future adapter must derive every observation
from its own live sources and retain sole authority over the simulator bridge.
"""
from dataclasses import dataclass
import math
from shield_vio.ros2.recovery_contract import Phase


@dataclass(frozen=True)
class LiveObservation:
    wall_s: float
    sim_ns: int
    clock_wall_s: float
    vio_ns: int
    vio_wall_s: float
    map_ns: int
    map_position_error_m: float
    map_yaw_error_deg: float
    scan_ns: int
    scan_wall_s: float
    scan_clear: bool
    tf_consistent: bool
    exclusive_authority: bool
    goal_uuid: str
    controller_active: bool


@dataclass(frozen=True)
class ControllerCommand:
    goal_uuid: str
    received_wall_s: float
    received_sim_ns: int
    linear_x: float
    angular_z: float


class RecoveryCommandGate:
    """A recovered goal gets one explicit arm; any later invalid input latches zero."""

    def __init__(self,contract):
        self.contract=contract
        self.token=None
        self.uuid=None
        self.failed_reason=None
        self.last_sim_ns=None
        self.last_wall_s=None
        self.clock_progress_wall=None

    def _fail(self,reason):
        if self.failed_reason is None:
            self.failed_reason=reason
        return 0.,0.,self.failed_reason

    def arm(self,token,mission_goal,new_goal_uuid,old_goal_uuid):
        if self.failed_reason is not None or self.token is not None:
            self._fail('gate cannot be rearmed'); return False
        if (type(token) is not int or token<=0 or token!=self.contract.token or self.contract.phase is not Phase.RUN or
                self.contract.goal!=mission_goal or not mission_goal or not isinstance(new_goal_uuid,str) or not new_goal_uuid or
                not isinstance(old_goal_uuid,str) or not old_goal_uuid or new_goal_uuid==old_goal_uuid):
            self._fail('unverified recovery or reused goal identity'); return False
        self.token=token; self.uuid=new_goal_uuid
        return True

    def step(self,obs,command):
        if self.failed_reason is not None:
            return 0.,0.,self.failed_reason
        if self.token is None:
            return 0.,0.,'unarmed'
        if self.contract.token!=self.token or self.contract.phase is not Phase.RUN:
            return self._fail('recovery contract no longer permits motion')
        try:
            if (not all(math.isfinite(x) for x in (obs.wall_s,obs.clock_wall_s,obs.vio_wall_s,obs.scan_wall_s,
                                                  obs.map_position_error_m,obs.map_yaw_error_deg)) or
                    any(type(t) is not int or t<0 for t in (obs.sim_ns,obs.vio_ns,obs.map_ns,obs.scan_ns)) or
                    obs.sim_ns==0):
                return self._fail('invalid source timestamp or residual')
            if ((self.last_sim_ns is not None and obs.sim_ns<self.last_sim_ns) or
                    (self.last_wall_s is not None and obs.wall_s<self.last_wall_s) or
                    not self.contract.tick(obs.wall_s)):
                return self._fail('clock regression')
            if self.last_sim_ns is None or obs.sim_ns>self.last_sim_ns:
                self.clock_progress_wall=obs.wall_s
            self.last_sim_ns=obs.sim_ns; self.last_wall_s=obs.wall_s
            if (not 0<=obs.wall_s-obs.clock_wall_s<=.5 or
                    obs.wall_s-self.clock_progress_wall>.5 or
                    not 0<=obs.wall_s-obs.vio_wall_s<=.5 or not 0<=obs.wall_s-obs.scan_wall_s<=.5 or
                    not 0<=obs.sim_ns-obs.vio_ns<=500_000_000 or
                    not 0<=obs.sim_ns-obs.scan_ns<=500_000_000 or
                    not 0<=obs.sim_ns-obs.map_ns<=2_000_000_000):
                return self._fail('stale or future-dated live input')
            if (obs.scan_clear is not True or obs.tf_consistent is not True or obs.exclusive_authority is not True or
                    obs.controller_active is not True or obs.goal_uuid!=self.uuid or
                    not 0<=obs.map_position_error_m<=.15 or not 0<=obs.map_yaw_error_deg<=10.):
                return self._fail('live estimator, scan, goal or authority interlock')
            if command is None:
                return self._fail('missing controller command')
            if (command.goal_uuid!=self.uuid or type(command.received_sim_ns) is not int or
                    not all(math.isfinite(v) for v in (command.received_wall_s,command.linear_x,command.angular_z)) or
                    not 0<=obs.wall_s-command.received_wall_s<=.25 or
                    not 0<=obs.sim_ns-command.received_sim_ns<=250_000_000 or
                    not -.15<=command.linear_x<=.15 or not -.5<=command.angular_z<=.5):
                return self._fail('invalid, stale or out-of-envelope command')
            return command.linear_x,command.angular_z,'guarded simulator candidate'
        except (AttributeError,TypeError,ValueError,OverflowError):
            return self._fail('malformed live evidence')
