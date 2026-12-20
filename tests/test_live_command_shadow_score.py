import unittest

from scripts.evaluate_live_command_shadow import first_hold_context, score
from test_moving_vio_handoff import pose


def row(**overrides):
    data=dict(stamp_ns=2_000_000_000,anchor_ns=1_000_000_000,arrival_wall_s=10.,
              window_s=1,duration_s=1.,command_dx_m=.1,command_dy_m=0.,
              odom_dx_m=-.1,odom_dy_m=0.,residual_m=.2)
    return data | overrides


class LiveShadowScoreTests(unittest.TestCase):
    def test_scoring_preserves_truth_independent_residual(self):
        truth=[pose(1,.1),pose(2,.2)]
        summary,entries=score([row()],truth,1_000_000_000,2_000_000_000)
        self.assertEqual(summary['moving_command_windows'],1)
        self.assertAlmostEqual(entries[0]['odom_truth_error_m'],.2)
        self.assertAlmostEqual(entries[0]['command_truth_error_m'],0.)
        self.assertAlmostEqual(summary['windows']['1']['residual_truth_error_difference_m']['max'],0.)

    def test_missing_truth_and_outside_mission_not_fabricated(self):
        summary,entries=score([row()], [pose(1,.1)],1_000_000_000,2_000_000_000)
        self.assertFalse(entries)
        self.assertEqual(summary['missing_truth_windows'],1)
        summary,_=score([row()], [pose(1,.1)],1_500_000_000,2_000_000_000)
        self.assertEqual(summary['moving_command_windows'],0)

    def test_forged_residual_and_duplicate_time_rejected(self):
        truth=[pose(1,.1),pose(2,.2)]
        for trace in ([row(residual_m=0.)],[row(),row()],[row(duration_s=1.1)]):
            with self.assertRaises(ValueError):
                score(trace,truth,1_000_000_000,2_000_000_000)

    def test_pre_hold_requires_wall_arrival_before_hold(self):
        mission={'start_ns':0,'end_ns':3_000_000_000,'recovery_supervisor_state':'HOLD_RELOCALIZE'}
        command={'state':'HOLD_RELOCALIZE','sim_ns':2_500_000_000,'wall_s':5.,
                 'visual_features':12,'heuristic_score':.8,'scan_ok':1,'map_ok':1,'sensor_ok':1,
                 'applied_v':0.,'applied_w':0.}
        records=[{'window_s':1,'stamp_ns':2_000_000_000,'arrival_wall_s':4.,'residual_m':.1},
                 {'window_s':1,'stamp_ns':2_400_000_000,'arrival_wall_s':6.,'residual_m':.9}]
        result=first_hold_context([command],records,mission)
        self.assertTrue(result['applied_zero'])
        self.assertEqual(result['windows']['1']['pre_hold_windows'],1)
        self.assertEqual(result['windows']['1']['max_residual_m'],.1)
