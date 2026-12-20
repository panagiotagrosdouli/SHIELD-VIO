import math
import unittest

from scripts.evaluate_mission_command_consistency import advance, commands_from_rows, integrate, evaluate
from test_moving_vio_handoff import pose


class CommandConsistencyTests(unittest.TestCase):
    def test_exact_arc(self):
        x,y,a=advance(1.,1.,math.pi/2)
        self.assertAlmostEqual(x,1.)
        self.assertAlmostEqual(y,1.)
        self.assertAlmostEqual(a,math.pi/2)

    def test_integrates_applied_not_requested_and_duplicates(self):
        trace=[dict(sim_ns=0,applied_v=0.,applied_w=0.,requested_v=9.),
               dict(sim_ns=0,applied_v=.1,applied_w=0.,requested_v=9.),
               dict(sim_ns=50_000_000,applied_v=.2,applied_w=0.,requested_v=9.)]
        self.assertAlmostEqual(integrate(commands_from_rows(trace),0,100_000_000)[0],.015)

    def test_missing_and_nonfinite_evidence(self):
        self.assertIsNone(integrate([(0,(.1,0.))],0,200_000_000))
        self.assertIsNone(integrate([(100_000_000,(.1,0.))],0,100_000_000))
        with self.assertRaises(ValueError):
            commands_from_rows([dict(sim_ns=1,applied_v=math.nan,applied_w=0.)])

    def test_wrong_direction_detected_with_normal_speed(self):
        stamps=[i/20 for i in range(61)]
        commands=[(round(t*1e9),(.1,0.)) for t in stamps]
        odom=[pose(t,-.1*t,'odom') for t in stamps]
        truth=[pose(t,.1*t) for t in stamps]
        summary,entries=evaluate(odom,truth,commands,0,3_000_000_000)
        self.assertAlmostEqual(summary['1']['command_odom_residual_m']['median'],.2)
        self.assertAlmostEqual(summary['1']['command_truth_error_m']['max'],0.)
        self.assertAlmostEqual(summary['3']['odom_truth_error_m']['max'],.6)
        self.assertEqual(len([r for r in entries if r['window_s']==5]),0)
