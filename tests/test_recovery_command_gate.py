from dataclasses import replace
import math
import unittest
from shield_vio.ros2.recovery_contract import Phase, RecoveryContract
from shield_vio.ros2.recovery_command_gate import ControllerCommand, LiveObservation, RecoveryCommandGate


def ready():
    c=RecoveryContract()
    token=c.begin(1.,'mission-goal')
    for phase in (Phase.CANCEL_PENDING,Phase.STOP_CONFIRM,Phase.RESTART_PENDING,
                  Phase.LOCALIZE,Phase.TRANSFER_PENDING,Phase.REPLAN_PENDING):
        assert c.advance(2.,token,phase,verified=True,goal='mission-goal')
    g=RecoveryCommandGate(c)
    assert g.arm(token,'mission-goal','new-action','old-action')
    return c,g


def inputs():
    return (LiveObservation(3.,3_000_000_000,3.,3_000_000_000,3.,2_900_000_000,.08,4.,
                            3_000_000_000,3.,True,True,True,'new-action',True),
            ControllerCommand('new-action',3.,3_000_000_000,.08,.2))


class RecoveredCommandGateTests(unittest.TestCase):
    def test_no_initial_or_stale_token_release(self):
        c=RecoveryContract(); g=RecoveryCommandGate(c)
        self.assertEqual(g.step(*inputs())[:2],(0.,0.))
        self.assertFalse(g.arm(0,'mission-goal','new','old'))
        c,g=ready()
        c.begin(3.,'next-goal')
        self.assertEqual(g.step(*inputs())[:2],(0.,0.))

    def test_valid_same_goal_and_completed_contract(self):
        _,g=ready()
        self.assertEqual(g.step(*inputs())[:2],(.08,.2))
        self.assertFalse(g.arm(1,'mission-goal','new-action','old-action'))
        self.assertEqual(g.step(*inputs())[:2],(0.,0.))

    def test_all_live_interlocks_latch_zero(self):
        for changes in ({'scan_clear':False},{'tf_consistent':False},{'exclusive_authority':False},
                        {'controller_active':False},{'goal_uuid':'old-action'},{'vio_ns':1},
                        {'scan_wall_s':2.},{'map_ns':1},{'map_position_error_m':.151},
                        {'map_yaw_error_deg':math.nan},{'vio_ns':4_000_000_000}):
            with self.subTest(changes=changes):
                _,g=ready(); obs,cmd=inputs()
                self.assertEqual(g.step(replace(obs,**changes),cmd)[:2],(0.,0.))
                self.assertEqual(g.step(obs,cmd)[:2],(0.,0.))

    def test_stalled_clock_and_invalid_command(self):
        _,g=ready(); obs,cmd=inputs()
        self.assertEqual(g.step(obs,cmd)[:2],(.08,.2))
        self.assertEqual(g.step(replace(obs,wall_s=3.6,clock_wall_s=3.6,vio_wall_s=3.6,scan_wall_s=3.6),
                                replace(cmd,received_wall_s=3.6))[:2],(0.,0.))
        for bad in (None,replace(cmd,linear_x=.16),replace(cmd,angular_z=math.inf),
                    replace(cmd,goal_uuid='old-action'),replace(cmd,received_wall_s=2.)):
            _,g=ready()
            self.assertEqual(g.step(obs,bad)[:2],(0.,0.))

    def test_reused_action_uuid_rejected(self):
        c,_=ready(); gate=RecoveryCommandGate(c)
        self.assertFalse(gate.arm(c.token,'mission-goal','same','same'))
