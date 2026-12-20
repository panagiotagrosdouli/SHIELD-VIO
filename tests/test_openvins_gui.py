import unittest

from scripts.verify_openvins_gui import gate


class OpenVinsGuiTest(unittest.TestCase):
    def test_graphical_navigation_gate(self):
        mission = dict(start_ns=1_000_000_000, end_ns=2_000_000_000,
                       last_readiness={"lifecycle_active": True}, mission_complete=True,
                       completed_goals=1, smoke=True, goal_count=1)
        stamps = list(range(mission["start_ns"], mission["end_ns"]+1, 50_000_000))
        truth = [dict(timestamp_ns=t, x=i*.04, y=0) for i, t in enumerate(stamps)]
        odom = [dict(row, z=0) for row in truth]
        commands = [dict(sim_ns=t, applied_v=.12) for t in stamps]
        graph = dict(graph_nodes=3, mapping_observed=True)
        adapter = dict(source="/ov_msckf/shield_fused_odom", truth_used=False,
                       accepted=12, last_accepted_stamp_ns=mission["end_ns"])
        video = dict(streams=[dict(width=1920, height=1080)], format=dict(duration="5.1"))

        def check(**changes):
            args = dict(mission=mission, truth=truth, commands=commands, graph=graph,
                        adapter=adapter, odom=odom, frontend="openvins", revision="pinned",
                        expected="pinned", video=video)
            return gate(**dict(args, **changes))["passed"]

        self.assertTrue(check())
        self.assertFalse(check(frontend="stereo"))
        self.assertFalse(check(revision="different"))
        self.assertFalse(check(adapter=dict(adapter, truth_used=True)))
        self.assertFalse(check(odom=odom[:5]))
        self.assertFalse(check(truth=truth[::4]))
        self.assertFalse(check(video={}))
        self.assertFalse(check(mission=dict(mission, mission_complete=False)))


if __name__ == "__main__":
    unittest.main()
