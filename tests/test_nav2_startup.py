"""Offline regression for startup gating, independent of ROS installation."""
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from shield_vio.ros2.mission_nav2 import (_ManagedStartup, _goal_interlock_reason,
                                          _startup_inputs_ready)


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


if __name__ == "__main__":
    unittest.main()
