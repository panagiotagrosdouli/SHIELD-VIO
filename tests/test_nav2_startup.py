"""Offline regression for startup gating, independent of ROS installation."""
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from shield_vio.ros2.mission_nav2 import _ManagedStartup, _startup_inputs_ready


class TestStartup(unittest.TestCase):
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


if __name__ == "__main__":
    unittest.main()
