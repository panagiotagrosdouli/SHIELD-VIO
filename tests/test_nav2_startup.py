"""Offline regression for startup gating, independent of ROS installation."""
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from shield_vio.ros2.mission_nav2 import (_ManagedStartup, _can_replan_after_interlock,
                                          _goal_interlock_reason, _startup_inputs_ready,
                                          _supervisor_inputs_ready)


class TestStartup(unittest.TestCase):
    def test_goal_interlock_allows_only_motion_states(self):
        self.assertIsNone(_goal_interlock_reason("UNKNOWN"))
        self.assertIsNone(_goal_interlock_reason("RUN"))
        self.assertIsNone(_goal_interlock_reason("SLOW"))
        for state in ("INDEPENDENT_STOP", "HOLD_DIVERGENCE", "HOLD_RELOCALIZE",
                      "RECOVERY_DWELL", "OPERATOR_HOLD"):
            with self.subTest(state=state):
                self.assertIn(state, _goal_interlock_reason(state))

    def test_requires_all_real_inputs(self):
        valid = dict(map_ready=True, tf=True, odom_tf=True, clock_ns=1, fault_relay=1)
        self.assertTrue(_startup_inputs_ready(valid))
        for name in valid:
            with self.subTest(missing=name):
                self.assertFalse(_startup_inputs_ready({**valid, name: 0}))

    def test_requires_fresh_healthy_supervisor_before_first_goal(self):
        valid = dict(supervisor_state="WAIT_COMMAND", supervisor_state_fresh=True,
                     health_scan_ok=True, health_sensor_ok=True, health_map_ok=True)
        self.assertTrue(_supervisor_inputs_ready(valid))
        for name in valid:
            with self.subTest(missing=name):
                broken = {**valid, name: False if name != "supervisor_state" else "INDEPENDENT_STOP"}
                self.assertFalse(_supervisor_inputs_ready(broken))

    def test_waits_until_inputs_and_manager_ready_then_requests_once(self):
        startup = _ManagedStartup()
        client = Mock()
        request = object()
        client.service_is_ready.return_value = False
        self.assertFalse(startup.step(False, client, request))
        self.assertFalse(startup.step(True, client, request))
        client.call_async.assert_not_called()
        client.service_is_ready.return_value = True
        future = client.call_async.return_value
        future.done.return_value = False
        self.assertFalse(startup.step(True, client, request))
        self.assertEqual(startup.status, "requested")
        self.assertFalse(startup.step(True, client, request))
        client.call_async.assert_called_once_with(request)
        future.done.return_value = True
        future.result.return_value = SimpleNamespace(success=True)
        self.assertTrue(startup.step(True, client, request))
        self.assertEqual(startup.status, "succeeded")
        self.assertTrue(startup.step(True, client, request))
        client.call_async.assert_called_once_with(request)

    def test_rejected_transition_fails_closed(self):
        startup = _ManagedStartup()
        client = Mock()
        client.service_is_ready.return_value = True
        future = client.call_async.return_value
        future.done.return_value = True
        future.result.return_value = SimpleNamespace(success=False)
        self.assertFalse(startup.step(True, client, object()))
        with self.assertRaisesRegex(RuntimeError, "rejected STARTUP"):
            startup.step(True, client, object())
        self.assertEqual(startup.status, "failed")
        client.call_async.assert_called_once()

    def test_service_exception_fails_closed(self):
        startup = _ManagedStartup()
        client = Mock()
        client.service_is_ready.return_value = True
        future = client.call_async.return_value
        future.done.return_value = True
        future.result.side_effect = RuntimeError("transport failed")
        self.assertFalse(startup.step(True, client, object()))
        with self.assertRaisesRegex(RuntimeError, "transport failed"):
            startup.step(True, client, object())
        self.assertEqual(startup.status, "failed")


class TestCancellationEvidence(unittest.TestCase):
    def evidence(self, *, cancel_uuid=b'correct', return_code=0, status=5, terminal=True):
        from shield_vio.ros2.mission_nav2 import _cancel_goal_evidence
        handle=Mock()
        handle.goal_id.uuid=b'correct'
        future=Mock()
        future.done.side_effect=[False, terminal]
        future.result.return_value=SimpleNamespace(status=status)
        cancel=handle.cancel_goal_async.return_value
        cancel.done.return_value=True
        cancel.result.return_value=SimpleNamespace(return_code=return_code, goals_canceling=[
            SimpleNamespace(goal_id=SimpleNamespace(uuid=cancel_uuid))])
        evidence=_cancel_goal_evidence(handle,future,lambda predicate,deadline:predicate(),10.,
                                       canceled_status=5,terminal_statuses=(4,5,6))
        handle.cancel_goal_async.assert_called_once()
        return evidence

    def test_exact_goal_and_terminal_cancel_required(self):
        result=self.evidence()
        self.assertTrue(result['cancel_confirmed'])
        self.assertTrue(result['terminal_confirmed'])
        self.assertEqual(result['goal_id'],b'correct'.hex())

    def test_ack_only_is_not_terminal_evidence(self):
        result=self.evidence(terminal=False)
        self.assertTrue(result['cancel_acknowledged'])
        self.assertFalse(result['terminal_confirmed'])
        self.assertFalse(result['cancel_confirmed'])

    def test_wrong_uuid_rejection_and_racing_result_not_cancel_success(self):
        for result in (self.evidence(cancel_uuid=b'wrong'),self.evidence(return_code=1),
                       self.evidence(status=4),self.evidence(status=6)):
            self.assertTrue(result['terminal_confirmed'])
            self.assertFalse(result['cancel_confirmed'])


class TestRecoveryReplan(unittest.TestCase):
    def test_only_terminal_shield_holds_are_replan_candidates(self):
        confirmed = {"cancel_confirmed": True}
        self.assertTrue(_can_replan_after_interlock("HOLD_RELOCALIZE", confirmed))
        self.assertTrue(_can_replan_after_interlock("HOLD_DIVERGENCE", confirmed))
        for state in ("INDEPENDENT_STOP", "OPERATOR_HOLD", "WAIT_COMMAND", "RUN"):
            with self.subTest(state=state):
                self.assertFalse(_can_replan_after_interlock(state, confirmed))

    def test_unconfirmed_cancellation_never_releases_replan(self):
        for state in ("HOLD_RELOCALIZE", "HOLD_DIVERGENCE"):
            self.assertFalse(_can_replan_after_interlock(state, {"cancel_confirmed": False}))


class TestGoalStartupInterlock(unittest.TestCase):
    def test_wait_and_dwell_before_and_after_permission(self):
        from shield_vio.ros2.mission_nav2 import _GoalStartupInterlock
        gate=_GoalStartupInterlock(1.)
        self.assertIsNone(gate.reason('WAIT_COMMAND',2.,2.))
        self.assertIsNone(gate.reason('RECOVERY_DWELL',3.,3.))
        self.assertIsNone(gate.reason('RUN',4.,4.))
        self.assertIsNone(gate.reason('WAIT_COMMAND',5.,5.))
        self.assertIsNone(gate.reason('RECOVERY_DWELL',14.,14.))
        self.assertIsNone(gate.reason('WAIT_COMMAND',15.,15.))
        self.assertIsNotNone(gate.reason('WAIT_COMMAND',35.,35.))

    def test_motion_between_pauses_resets_budget_not_real_holds(self):
        from shield_vio.ros2.mission_nav2 import _GoalStartupInterlock
        gate=_GoalStartupInterlock(1.)
        self.assertIsNone(gate.reason('RUN',2.,2.))
        self.assertIsNone(gate.reason('WAIT_COMMAND',3.,3.))
        self.assertIsNone(gate.reason('SLOW',12.,12.))
        self.assertIsNone(gate.reason('WAIT_COMMAND',13.,13.))
        self.assertIsNotNone(gate.reason('HOLD_RELOCALIZE',14.,14.))
        self.assertIsNotNone(gate.reason('WAIT_COMMAND',16.,14.))
        self.assertIsNotNone(gate.reason('INDEPENDENT_STOP',17.,17.))

    def test_transient_command_gap_replay(self):
        from shield_vio.ros2.mission_nav2 import _GoalStartupInterlock
        # Observed transition shape in real clean_baseline mission archive:
        # RUN -> brief missing command -> RUN. No motion is permitted in the gap.
        gate=_GoalStartupInterlock(0.)
        for t,state in ((0.,'WAIT_COMMAND'),(.121,'RUN'),(5.160,'WAIT_COMMAND'),
                        (5.195,'RUN')):
            self.assertIsNone(gate.reason(state,t,t))
        self.assertIsNotNone(gate.reason('INDEPENDENT_STOP',5.4,5.4))

    def test_real_hold_stale_and_timeout_not_excused(self):
        from shield_vio.ros2.mission_nav2 import _GoalStartupInterlock
        for state in ('INDEPENDENT_STOP','HOLD_DIVERGENCE','HOLD_RELOCALIZE','OPERATOR_HOLD','UNKNOWN'):
            self.assertIsNotNone(_GoalStartupInterlock(1.).reason(state,2.,2.))
        self.assertIsNone(_GoalStartupInterlock(1.).reason('WAIT_COMMAND',12.,12.))
        self.assertIsNotNone(_GoalStartupInterlock(1.).reason('WAIT_COMMAND',32.,32.))
        self.assertIsNotNone(_GoalStartupInterlock(1.).reason('RUN',3.,1.))

    def test_no_command_state_cannot_hide_actual_fault(self):
        from shield_vio.ros2.mission_policy import Supervisor
        self.assertEqual(Supervisor(True).step(1.,None,True,True,True,0.),(0.,0.,'WAIT_COMMAND'))
        self.assertEqual(Supervisor(True).step(1.,None,False,True,True,0.),(0.,0.,'INDEPENDENT_STOP'))
        self.assertEqual(Supervisor(True).step(1.,None,True,True,True,0.,False),(0.,0.,'HOLD_DIVERGENCE'))
        self.assertEqual(Supervisor(True).step(1.,None,True,False,True,0.),(0.,0.,'HOLD_RELOCALIZE'))


if __name__ == "__main__":
    unittest.main()
