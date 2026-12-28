import math
import unittest
from scripts.replay_continuous_vio_handoff import replay
from shield_vio.ros2.recovery_contract import EpochTransfer, Phase, RecoveryContract, compose, distance, inverse
from shield_vio.ros2.mission_recovery import MissionRecoveryCoordinator
from test_moving_vio_handoff import fixture


class ContractTests(unittest.TestCase):
    def test_runtime_coordinator_requires_ordered_live_evidence(self):
        r = MissionRecoveryCoordinator(dwell_s=2.)
        token = r.begin(0., "goal-a", epoch=4, odom_stamp_ns=100, tf_stamp_ns=110)
        self.assertFalse(r.motion_allowed)
        self.assertFalse(r.confirm_cancel(1., token, cancelled=False,
                                          supervisor_state="INDEPENDENT_STOP"))
        self.assertTrue(r.confirm_cancel(2., token, cancelled=True,
                                         supervisor_state="INDEPENDENT_STOP"))
        self.assertTrue(r.confirm_cancel(3., token, cancelled=True,
                                         supervisor_state="INDEPENDENT_STOP"))
        self.assertFalse(r.observe_restart_epoch(4., token, epoch=4))
        self.assertTrue(r.observe_restart_epoch(5., token, epoch=5))
        self.assertFalse(r.observe_localization(6., token, epoch=5, odom_stamp_ns=100,
                                                tf_stamp_ns=111, map_tf_available=True))
        self.assertTrue(r.observe_localization(7., token, epoch=5, odom_stamp_ns=101,
                                               tf_stamp_ns=111, map_tf_available=True))
        self.assertFalse(r.ready_for_replan(8., token, supervisor_state="RUN", health_ok=False))
        self.assertFalse(r.ready_for_replan(9., token, supervisor_state="INDEPENDENT_STOP",
                                            health_ok=True))
        self.assertFalse(r.ready_for_replan(11., token, supervisor_state="INDEPENDENT_STOP",
                                            health_ok=True))
        self.assertFalse(r.ready_for_replan(12., token, supervisor_state="IDLE_READY", health_ok=True))
        self.assertTrue(r.ready_for_replan(14., token, supervisor_state="IDLE_READY", health_ok=True))
        self.assertTrue(r.acknowledge_replan(14., token, goal="goal-a"))
        self.assertTrue(r.motion_allowed)

    def test_runtime_coordinator_rejects_wrong_epoch_and_goal(self):
        r = MissionRecoveryCoordinator()
        token = r.begin(0., "goal-a", epoch=1, odom_stamp_ns=10, tf_stamp_ns=10)
        r.confirm_cancel(1., token, cancelled=True, supervisor_state="HOLD_RELOCALIZE")
        r.confirm_cancel(2., token, cancelled=True, supervisor_state="HOLD_RELOCALIZE")
        self.assertFalse(r.observe_restart_epoch(3., token, epoch=0))
        r.observe_restart_epoch(4., token, epoch=2)
        r.observe_localization(5., token, epoch=2, odom_stamp_ns=11, tf_stamp_ns=11,
                               map_tf_available=True)
        r.ready_for_replan(6., token, supervisor_state="RUN", health_ok=True)
        self.assertTrue(r.ready_for_replan(8., token, supervisor_state="RUN", health_ok=True))
        self.assertFalse(r.acknowledge_replan(8., token, goal="goal-b"))
        self.assertFalse(r.motion_allowed)
        self.assertEqual(r.phase, Phase.FAILED)

    def test_transform_chain(self):
        previous=(2,3,math.pi/2); fresh=(5,6,-.3); mapped=(-2,4,1.3)
        transfer=EpochTransfer.from_estimates(1,previous,2,fresh,mapped)
        self.assertAlmostEqual(distance(transfer.odom_pose(2,fresh),previous)[0],0)
        self.assertAlmostEqual(distance(transfer.odom_pose(2,fresh),previous)[1],0)
        pose=(8,-2,2.)
        self.assertLess(max(distance(compose(transfer.map_from_odom,transfer.odom_pose(3,pose)),compose(mapped,pose))),1e-8)
        self.assertLess(max(distance(compose(mapped,inverse(mapped)),(0,0,0))),1e-8)
    def test_bad_epoch(self):
        with self.assertRaises(ValueError): EpochTransfer.from_estimates(2,(0,0,0),1,(0,0,0),(0,0,0))
        with self.assertRaises(ValueError): EpochTransfer.from_estimates(1,(math.nan,0,0),2,(0,0,0),(0,0,0))
    def test_release_requires_all_confirmations(self):
        c=RecoveryContract(); token=c.begin(0,'goal-a')
        sequence=[Phase.CANCEL_PENDING,Phase.STOP_CONFIRM,Phase.RESTART_PENDING,Phase.LOCALIZE,Phase.TRANSFER_PENDING,Phase.REPLAN_PENDING]
        for i,p in enumerate(sequence,1):
            self.assertFalse(c.motion_allowed)
            self.assertTrue(c.advance(i,token,p,verified=True,goal='goal-a'))
        self.assertTrue(c.motion_allowed)
        token2=c.begin(7,'goal-b'); self.assertNotEqual(token,token2)
        self.assertFalse(c.advance(8,token,Phase.CANCEL_PENDING,verified=True)); self.assertFalse(c.motion_allowed)
    def test_out_of_order_never_releases(self):
        c=RecoveryContract(); t=c.begin(0,'g'); self.assertFalse(c.advance(1,t,Phase.REPLAN_PENDING,verified=True,goal='g')); self.assertFalse(c.motion_allowed)
    def test_failed_cancel_latches(self):
        c=RecoveryContract(); t=c.begin(0,'g'); self.assertFalse(c.advance(1,t,Phase.CANCEL_PENDING)); self.assertEqual(c.phase,Phase.FAILED); self.assertIsNone(c.begin(2,'g'))
    def test_timeout_and_clock_regression(self):
        c=RecoveryContract(3); t=c.begin(0,'g'); self.assertFalse(c.advance(3,t,Phase.CANCEL_PENDING,verified=True)); self.assertFalse(c.motion_allowed)
        c=RecoveryContract(); c.begin(4,'g'); self.assertFalse(c.tick(3)); self.assertFalse(c.motion_allowed)
    def test_wrong_replan_goal(self):
        c=RecoveryContract(); t=c.begin(0,'g')
        for i,p in enumerate((Phase.CANCEL_PENDING,Phase.STOP_CONFIRM,Phase.RESTART_PENDING,Phase.LOCALIZE,Phase.TRANSFER_PENDING),1): self.assertTrue(c.advance(i,t,p,verified=True))
        self.assertFalse(c.advance(6,t,Phase.REPLAN_PENDING,verified=True,goal='other')); self.assertFalse(c.motion_allowed)
    def test_continuity_replay(self):
        g,m,e,maps,prior,fresh,truth,receipt,cmd=fixture(); result,trace=replay(g,e,maps,prior,fresh,receipt)
        self.assertTrue(result['passed'],result); self.assertFalse(result['truth_used']); self.assertGreater(len(trace),10)
    def test_replay_rejects_moving_restart(self):
        g,m,e,maps,prior,fresh,truth,receipt,cmd=fixture()
        maps[1]['x']-=.3
        with self.assertRaises(ValueError): replay(g,e,maps,prior,fresh,receipt)


if __name__=='__main__': unittest.main()
