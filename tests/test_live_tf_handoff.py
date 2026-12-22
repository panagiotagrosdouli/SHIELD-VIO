import unittest
from shield_vio.ros2.live_tf_handoff import preflight


class LiveTFHandoffTest(unittest.TestCase):
    def setUp(self):
        self.c = dict(passed=True, motion_authorized=False, truth_used=False,
                      diagnostic_only=True, candidate_map_from_odom=[.6, 0, .1],
                      odom_transform_changed=False, odom_from_fresh=[0, 0, 0],
                      support_end_ns=1_000_000_000)
        self.o = dict(odom_from_fresh=[0, 0, 0], expected_owner="/handoff",
                      map_odom_publishers=["/handoff"], stop_held=True,
                      old_goal_cancelled=True, truth_used=False,
                      stamp_ns=1_100_000_000)

    def test_pass_never_authorizes_motion(self):
        report = preflight(self.c, self.o)
        self.assertTrue(report["passed"])
        self.assertFalse(report["motion_authorized"])
        self.assertFalse(report["tf_published"])

    def test_observation_rejections(self):
        for changes in (dict(map_odom_publishers=["/handoff", "/slam"]),
                        dict(map_odom_publishers=[]), dict(stop_held=False),
                        dict(old_goal_cancelled=False), dict(truth_used=True),
                        dict(odom_from_fresh=[.01, 0, 0]),
                        dict(stamp_ns=2_000_000_000), dict(stamp_ns=0)):
            with self.subTest(changes=changes):
                self.assertFalse(preflight(self.c, self.o | changes)["passed"])

    def test_candidate_rejections(self):
        for changes in (dict(passed=False), dict(truth_used=True),
                        dict(motion_authorized=True), dict(odom_transform_changed=True),
                        dict(candidate_map_from_odom=[float("nan"), 0, 0])):
            with self.subTest(changes=changes):
                self.assertFalse(preflight(self.c | changes, self.o)["passed"])

    def test_missing_receipts(self):
        self.assertFalse(preflight({}, {})["passed"])
